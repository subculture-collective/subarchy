#!/usr/bin/env python3
"""Promote a tested edge build to the stable channel (ADR 0026, #350).

Main publishes every commit to edge only. A commit's build reaches stable
when the iso-net job of that commit's main push run (packages.yml) passed,
the run's publish job put the build on edge at least six days ago, and its
core is newer than the one stable lists. The record of both is Gitea's own
Actions run and job records, read through its API: a token that can write
to the repository can set a commit status, but not a job's result.

  pick [REF]           print the commit to promote: REF (a tag or commit;
                       the six days do not apply) or else the newest main
                       commit that qualifies. Prints nothing when none does.
                       Needs GITEA_TOKEN, which may read Actions runs.
  copy COMMIT WORKDIR  with the commit's package file names on standard
                       input: fetch each from edge and check it against
                       edge's signature, upload what stable lacks (the core
                       last), then check that stable's database lists
                       exactly those files. Refuses before any upload when
                       something does not match or is missing; only a debug
                       package edge does not have is left out. Prints
                       name=version for each package. Needs
                       SUBARCHY_PACKAGE_TOKEN.

Six days, not seven: the timer that starts a promotion fires each Monday
with up to an hour of random delay, and CI takes hours, so the build that
landed with last week's snapshot advance is a few hours short of seven days
old when the next promotion looks at it.
"""

from datetime import datetime
import contextlib
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

spec = importlib.util.spec_from_file_location("publish_packages", Path(__file__).with_name("publish-packages.py"))
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)

API = "https://git.subcult.tv/api/v1/repos/subculture-collective/subarchy"
WORKFLOW = "packages.yml@refs/heads/main"
INTERVAL = 6 * 24 * 3600
CORE = "subarchy"
# The public route refuses larger uploads (docs/package-publishing.md).
UPLOAD_LIMIT = 100_000_000


def get_json(path, token):
    """One Gitea API answer, with the publisher's retries for transient failures."""
    for attempt in range(publisher.ATTEMPTS):
        request = urllib.request.Request(
            f"{API}{path}",
            headers={"Authorization": f"token {token}", "Accept": "application/json", "User-Agent": "subarchy-ci/1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            if not publisher.transient(error):
                raise RuntimeError(f"Gitea API returned HTTP {error.code} for {path.split('?')[0]}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
            pass
        publisher.retry(f"Gitea API request for {path.split('?')[0]}", attempt)


def passed(job):
    return bool(job) and job.get("status") == "completed" and job.get("conclusion") == "success"


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def evidence(sha, token):
    """When the build of `sha` reached edge, and the run that shows it, if a
    main push run of packages.yml for that commit passed iso-net; else None."""
    runs = get_json(f"/actions/runs?event=push&head_sha={sha}&limit=50", token).get("workflow_runs") or []
    found = []
    for run in runs:
        if run.get("path") != WORKFLOW or run.get("event") != "push" or run.get("head_sha") != sha:
            continue
        jobs = {job.get("name"): job for job in get_json(f"/actions/runs/{run['id']}/jobs", token).get("jobs") or []}
        test, publish = jobs.get("iso-net"), jobs.get("publish")
        if passed(test) and passed(publish) and test.get("head_sha") == sha:
            found.append((timestamp(publish["completed_at"]), run.get("html_url", "")))
    return min(found) if found else None


def choose(commits, stable, since, now, interval=INTERVAL):
    """The newest of `commits` ((sha, release) pairs, newest first) whose
    release is above stable's, whose test passed (`since(sha)` gives when it
    reached edge) and that has been on edge for `interval` seconds."""
    for sha, release in commits:
        if release <= stable:
            return None
        found = since(sha)
        if found is not None and now - found[0] >= interval:
            return sha, release, found
    return None


def check_named(sha, release, stable, found):
    """A commit named by hand: its test must have passed, and stable must
    not have a newer build. Its own build again is allowed, so a run that
    stopped after the core upload can be finished and checked."""
    if found is None:
        raise RuntimeError(f"{sha}: no main push run of packages.yml passed iso-net for this commit; not promoting")
    if release < stable:
        raise RuntimeError(f"{sha}: stable already has a newer core (release {stable} > {release})")
    return sha, release, found


def fields(desc):
    """A desc file of a pacman database, as {"NAME": [values], ...}."""
    out = {}
    for block in desc.strip().split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("%") and lines[0].endswith("%"):
            out[lines[0].strip("%")] = lines[1:]
    return out


def entries(channel):
    """{name: (version, file name, SHA-256)} from the channel's signed database."""
    out = {}
    for desc in publisher.database(channel).values():
        f = fields(desc)
        name = (f.get("NAME") or [""])[0]
        out[name] = ((f.get("VERSION") or [""])[0], (f.get("FILENAME") or [""])[0], (f.get("SHA256SUM") or [""])[0])
    return out


def release_of(version):
    """The core's pkgrel as the commit count it was built from: 0.0.0-641 is 641."""
    return int(version.rsplit("-", 1)[1].split(".")[0]) if "-" in version else 0


def split(name):
    """A package file name as (package name, version)."""
    stem = name.removesuffix(".pkg.tar.zst")
    pkgname, pkgver, pkgrel, _arch = stem.rsplit("-", 3)
    return pkgname, f"{pkgver}-{pkgrel}"


class Missing(RuntimeError):
    """The channel does not serve this package file."""


def fetch(channel, name, dest):
    """Download a package file and its detached signature from a channel.
    The registry finds a file by substring, so only an answer that names
    the requested file counts (see publish-packages.py)."""
    for suffix in ("", ".sig"):
        target = dest.with_name(dest.name + suffix)
        for attempt in range(publisher.ATTEMPTS):
            request = urllib.request.Request(
                f"{publisher.REGISTRY}/{channel}/x86_64/{name}{suffix}?ci-check={time.time_ns()}",
                headers={"User-Agent": "subarchy-ci/1"},
            )
            try:
                with urllib.request.urlopen(request, timeout=600) as response:
                    if not suffix and response.headers.get_filename() != name:
                        raise Missing(f"{channel} does not serve {name}")
                    with target.open("wb") as out:
                        shutil.copyfileobj(response, out)
                break
            except urllib.error.HTTPError as error:
                error.close()
                if error.code == 404:
                    raise (RuntimeError if suffix else Missing)(f"{channel} does not serve {name}{suffix}") from None
                if not publisher.transient(error):
                    raise RuntimeError(f"download returned HTTP {error.code} for {name}{suffix}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
                pass
            publisher.retry(f"download of {channel}/{name}{suffix}", attempt)


def verify(signature, path):
    """The registry key, trusted from packaging/subarchy-keyring, signed these bytes."""
    result = subprocess.run(["pacman-key", "--verify", str(signature), str(path)], capture_output=True, text=True)
    if result.returncode:
        print(result.stdout + result.stderr, file=sys.stderr, end="")
    return result.returncode == 0


def vercmp(a, b):
    return int(subprocess.run(["vercmp", a, b], check=True, capture_output=True, text=True).stdout)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as data:
        for chunk in iter(lambda: data.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy(release, names, work, token):
    """Make stable serve exactly these package files from edge."""
    if len(set(names)) != len(names) or not names:
        raise RuntimeError("the package list is empty or repeats a file")
    packages = {}
    for name in names:
        try:
            if "/" in name or not name.endswith(".pkg.tar.zst"):
                raise ValueError
            packages[name] = split(name)
        except ValueError:
            raise RuntimeError(f"not a package file name: {name!r}") from None
    # The core of the commit's main build: its pkgrel is the commit count.
    cores = [name for name, (pkgname, _) in packages.items() if pkgname == CORE]
    if len(cores) != 1 or packages[cores[0]][1].rsplit("-", 1)[1] != str(release):
        raise RuntimeError(f"the package list does not hold the main build of release {release} of {CORE}")

    # Every check before the first upload: stable's files cannot be replaced
    # or removed, so a stop halfway would leave stable with part of a set.
    edge, stable = entries("edge"), entries("stable")
    digests, uploads = {}, []
    for name, (pkgname, version) in list(packages.items()):
        path = work / name
        try:
            fetch("edge", name, path)
        except Missing:
            # makepkg --packagelist names a debug package whenever the recipe
            # allows one, but the build makes it only from debug symbols, so
            # recipes without any (the keyring, scripts) never had one.
            if not pkgname.endswith("-debug"):
                raise
            print(f"not on edge, not promoted: {name} (no debug symbols in that build)", file=sys.stderr)
            del packages[name]
            continue
        if not verify(path.with_name(name + ".sig"), path):
            raise RuntimeError(f"edge's copy of {name} does not carry a valid registry signature")
        digests[name] = sha256(path)
        listed = edge.get(pkgname)
        if listed and listed[0] == version and listed[2] != digests[name]:
            raise RuntimeError(f"edge's database gives another SHA-256 for {name}")
        listed = stable.get(pkgname)
        if listed and listed[0] == version:
            if listed[2] != digests[name]:
                raise RuntimeError(f"stable's database gives no SHA-256 for {name}, or another one than edge's copy has")
            print(f"already on stable: {name}", file=sys.stderr)
            continue
        if listed and vercmp(listed[0], version) > 0:
            raise RuntimeError(f"stable lists {pkgname} {listed[0]}, newer than this build's {version}")
        if path.stat().st_size > UPLOAD_LIMIT:
            raise RuntimeError(f"{name} is over the 100 MB the public route accepts; upload edge's file to stable "
                               "through the origin, then run the promotion again (docs/package-publishing.md)")
        uploads.append(path)

    # The core last: it carries the snapshot date and names the build stable
    # is on, so until every other file is there, stable stays on the last one.
    uploads.sort(key=lambda path: path.name in cores)
    listed = publisher.published("stable")
    # publish() reports progress on stdout; keep that off this command's
    # stdout, which carries only the name=version targets the workflow's last
    # step hands to pacman.
    with contextlib.redirect_stdout(sys.stderr):
        for path in uploads:
            publisher.publish(path, "stable", token, listed)

    stable = entries("stable")
    for name, (pkgname, version) in packages.items():
        if stable.get(pkgname) != (version, name, digests[name]):
            raise RuntimeError(f"stable's database does not list {name} with edge's SHA-256")
    return [f"{pkgname}={version}" for pkgname, version in packages.values()]


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def main_commits():
    """Main's commits, newest first, with the core release each one builds."""
    for sha in git("rev-list", "--first-parent", "HEAD").split():
        yield sha, int(git("rev-list", "--count", sha))


def pick(ref, token, now):
    stable = release_of(entries("stable").get(CORE, ("", "", ""))[0])
    print(f"promote-stable: stable's core is release {stable}", file=sys.stderr)
    if ref:
        found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                               capture_output=True, text=True)
        sha = found.stdout.strip()
        if found.returncode or not sha:
            raise RuntimeError(f"{ref} names no commit in this checkout")
        if subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"]).returncode != 0:
            raise RuntimeError(f"{ref} is not a commit on main")
        chosen = check_named(sha, int(git("rev-list", "--count", sha)), stable, evidence(sha, token))
    else:
        chosen = choose(main_commits(), stable, lambda sha: evidence(sha, token), now)
    if chosen is None:
        print("promote-stable: no newer build has passed iso-net and been on edge for six days", file=sys.stderr)
        return None
    sha, release, (reached, url) = chosen
    on_edge = datetime.fromtimestamp(reached).astimezone().isoformat(timespec="minutes")
    print(f"promote-stable: {sha} (release {release}), on edge since {on_edge}, tested in {url}", file=sys.stderr)
    return sha


def main(argv):
    if os.environ.get("GITHUB_REF") != "refs/heads/main" or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise SystemExit("promotion runs only from promote.yml, started on main")
    if argv[:1] == ["pick"] and len(argv) <= 2:
        token = os.environ.get("GITEA_TOKEN", "")
        if not token:
            raise SystemExit("GITEA_TOKEN is missing")
        sha = pick(argv[1] if len(argv) == 2 else "", token, time.time())
        if sha:
            print(sha)
    elif argv[:1] == ["copy"] and len(argv) == 3:
        token = os.environ.get("SUBARCHY_PACKAGE_TOKEN", "")
        if not token:
            raise SystemExit("SUBARCHY_PACKAGE_TOKEN is missing")
        release = int(git("rev-list", "--count", argv[1]))
        names = sys.stdin.read().split()
        for target in copy(release, names, Path(argv[2]), token):
            print(target)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, urllib.error.URLError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"promote-stable: {error}") from None
