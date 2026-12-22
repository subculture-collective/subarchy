#!/usr/bin/env python3
"""Report Arch security fixes that the stable snapshot lacks (issue #291).

Reads the Arch security tracker (https://security.archlinux.org/all.json)
and the core, extra and multilib databases of the pinned Arch snapshot
(default/pacman/snapshot) from the Arch Linux Archive. The packages checked
are those the install lists (install/packages/*.txt) name, with everything
they depend on, as the snapshot resolves them. An advisory group counts
when one of its packages is in that set and the snapshot's version is at
least the group's affected version and older than its fixed one. (A
snapshot is weeks behind Arch, so it is rarely older than the affected
version; when it is, the tracker cannot say whether it is affected.)

It writes one issue, found by its fixed title:

  - a fix is missing and no open issue exists: open one;
  - a fix is missing and the open issue's text differs: update it;
  - nothing is missing: close the open issue.

If a source could not be read, the script fails and leaves the issue as it
is. It changes no snapshot; docs/package-publishing.md says when and how to
advance early.

Usage: security-advisories.py [--dry-run] [--snapshot YYYY/MM/DD] [--root DIR]
  --dry-run   print the report and write no issue
  --snapshot  check this archive date instead of the pinned one
Environment: GH_TOKEN (the workflow's GITHUB_TOKEN) and GH_REPO (owner/name)
are needed to write the issue.
"""

import argparse
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import urllib.request

TITLE = "Security fixes missing from the stable snapshot"
MARKER = "<!-- security-advisories -->"
TRACKER = "https://security.archlinux.org/all.json"
ARCHIVE = "https://archive.archlinux.org/repos/{date}/{repo}/os/x86_64/{repo}.db"
REPOS = ("core", "extra", "multilib")
GITHUB = "https://api.github.com"
SEVERITY = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


def http_get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "subarchy-security-check"})
    with urllib.request.urlopen(request, timeout=120) as r:
        return r.read()


def _segments(s):
    return re.findall(r"[0-9]+|[A-Za-z]+", s)


def _cmp_part(a, b):
    """pacman's rpmvercmp, simplified: digit runs compare as numbers, a
    number is newer than letters, and a longer version with an equal prefix
    is newer unless its next part is letters (1.0rc1 is older than 1.0)."""
    sa, sb = _segments(a), _segments(b)
    for x, y in zip(sa, sb):
        if x == y:
            continue
        if x.isdigit() and y.isdigit():
            return 1 if int(x) > int(y) else -1
        if x.isdigit() != y.isdigit():
            return 1 if x.isdigit() else -1
        return 1 if x > y else -1
    if len(sa) == len(sb):
        return 0
    longer, n = (sa, 1) if len(sa) > len(sb) else (sb, -1)
    return n if longer[min(len(sa), len(sb))].isdigit() else -n


def vercmp(a, b):
    """Compare '[epoch:]version[-release]' like pacman's vercmp: -1, 0 or 1."""
    def split(v):
        epoch, _, rest = v.rpartition(":") if ":" in v else ("0", "", v)
        ver, _, rel = rest.rpartition("-") if "-" in rest else (rest, "", "")
        return int(epoch or 0), ver, rel
    (ea, va, ra), (eb, vb, rb) = split(a), split(b)
    if ea != eb:
        return 1 if ea > eb else -1
    return _cmp_part(va, vb) or (_cmp_part(ra, rb) if ra and rb else 0)


def parse_db(data):
    """A repository database (gzip tar) -> {name: {version, base, depends, provides}}."""
    packages = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar.getmembers():
            if not member.name.endswith("/desc"):
                continue
            fields, key = {}, None
            for line in tar.extractfile(member).read().decode().splitlines():
                if line.startswith("%") and line.endswith("%"):
                    key = line.strip("%")
                    fields[key] = []
                elif line and key:
                    fields[key].append(line)
            name = fields["NAME"][0]
            packages[name] = {
                "version": fields["VERSION"][0],
                "base": fields.get("BASE", [name])[0],
                "depends": [re.split(r"[<>=]", d, maxsplit=1)[0] for d in fields.get("DEPENDS", [])],
                "provides": [re.split(r"[<>=]", p, maxsplit=1)[0] for p in fields.get("PROVIDES", [])],
            }
    return packages


def install_list(root):
    names = []
    for path in sorted(Path(root, "install", "packages").glob("*.txt")):
        for line in path.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                names.append(line)
    return names


def closure(names, packages):
    """The packages `names` pull in through their dependencies. Names the
    snapshot does not have (Subarchy's own packages, a group) resolve to
    nothing here; their Arch dependencies are not followed."""
    providers = {}
    for name, p in sorted(packages.items()):
        for provided in p["provides"]:
            providers.setdefault(provided, name)
    seen, todo = set(), list(names)
    while todo:
        name = todo.pop()
        name = name if name in packages else providers.get(name)
        if name is None or name in seen:
            continue
        seen.add(name)
        todo.extend(packages[name]["depends"])
    return seen


def missing_fixes(groups, packages, installed):
    rows = []
    for g in groups:
        if g.get("status") == "Not affected" or not g.get("fixed"):
            continue
        for pkg in g["packages"]:
            hits = [n for n in installed if n == pkg or packages[n]["base"] == pkg]
            for name in sorted(hits):
                have = packages[name]["version"]
                # Older than the version the tracker names as affected is
                # not counted: xz 5.4 was never affected by the 5.6 backdoor.
                if vercmp(have, g["fixed"]) < 0 and not (g.get("affected") and vercmp(have, g["affected"]) < 0):
                    rows.append({"group": g["name"], "severity": g.get("severity", "Unknown"),
                                 "package": name, "snapshot": have, "fixed": g["fixed"],
                                 "issues": g.get("issues", []), "type": g.get("type", "")})
    rows.sort(key=lambda r: (SEVERITY.get(r["severity"], 9), r["package"], r["group"]))
    return rows


def render(rows, snapshot, checked, today):
    lines = [MARKER, "",
             f"As of {today}, {len(rows)} Arch security fix(es) are newer than the stable snapshot "
             f"`{snapshot}`, in packages a new install has ({checked} packages checked). "
             "This issue is rewritten each week; no snapshot was changed.", "",
             "| Severity | Package | In the snapshot | Fixed in | Group | Type |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['severity']} | {r['package']} | {r['snapshot']} | {r['fixed']} | "
                     f"[{r['group']}](https://security.archlinux.org/{r['group']}) | {r['type']} |")
    lines += ["", "A High or Critical row is reason to advance the snapshot early: see "
              "\"Advancing early for a security fix\" in `docs/package-publishing.md`.", "",
              "Written by `.github/workflows/security-advisories.yml`; it closes this issue "
              "when nothing is missing."]
    return "\n".join(lines)


def api(method, path, token, body=None):
    request = urllib.request.Request(
        f"{GITHUB}{path}", method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
                 "User-Agent": "subarchy-security-check", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def sync_issue(repo, token, body, missing, call=api):
    issues = call("GET", f"/repos/{repo}/issues?state=open&per_page=100", token)
    existing = next((i for i in issues if "pull_request" not in i and i["title"] == TITLE), None)
    if missing:
        if existing is None:
            return f"opened #{call('POST', f'/repos/{repo}/issues', token, {'title': TITLE, 'body': body})['number']}"
        if existing["body"] != body:
            call("PATCH", f"/repos/{repo}/issues/{existing['number']}", token, {"body": body})
            return f"updated #{existing['number']}"
        return f"#{existing['number']} already current"
    if existing is None:
        return "nothing missing and no open issue"
    number = existing["number"]
    call("POST", f"/repos/{repo}/issues/{number}/comments", token,
         {"body": "The stable snapshot now has every tracked fix; closing."})
    call("PATCH", f"/repos/{repo}/issues/{number}", token, {"state": "closed"})
    return f"closed #{number}"


def main(argv=None, get=http_get, call=api, now=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--snapshot")
    parser.add_argument("--root", default=str(Path(__file__).parents[2]))
    args = parser.parse_args(argv)
    snapshot = args.snapshot or Path(args.root, "default", "pacman", "snapshot").read_text().strip()
    if not re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", snapshot):
        print(f"security-advisories: not a snapshot date: {snapshot}", file=sys.stderr)
        return 2
    packages = {}
    for repo in REPOS:
        packages.update(parse_db(get(ARCHIVE.format(date=snapshot, repo=repo))))
    groups = json.loads(get(TRACKER))
    installed = closure(install_list(args.root), packages)
    rows = missing_fixes(groups, packages, installed)
    today = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    body = render(rows, snapshot, len(installed), today)
    print(body if rows else f"Snapshot {snapshot} has every tracked fix for the {len(installed)} packages checked.")
    if args.dry_run:
        print("\n(dry run: no issue written)")
        return 0
    token, repo = os.environ.get("GH_TOKEN"), os.environ.get("GH_REPO")
    if not token or not repo:
        print("GH_TOKEN and GH_REPO are required to write the issue", file=sys.stderr)
        return 2
    print(sync_issue(repo, token, body, bool(rows), call))
    return 0


if __name__ == "__main__":
    sys.exit(main())
