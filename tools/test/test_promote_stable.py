#!/usr/bin/env python3
"""Promotion from edge to stable (#350): which build, and when it refuses.

No network, registry, Gitea or pacman: every request and command is a fake.
"""

import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import MagicMock, patch


spec = importlib.util.spec_from_file_location("promote_stable", Path(__file__).parents[1] / "ci/promote-stable.py")
promote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(promote)

DAY = 24 * 3600
NOW = 1_800_000_000.0


class Choose(unittest.TestCase):
    def test_the_newest_tested_build_that_sat_six_days(self):
        commits = [("e", 105), ("d", 104), ("c", 103), ("b", 102), ("a", 101)]
        edge = {"e": None, "d": (NOW - 2 * DAY, "run-d"), "c": (NOW - 7 * DAY, "run-c"), "b": (NOW - 8 * DAY, "run-b")}
        chosen = promote.choose(commits, 101, edge.get, NOW)
        self.assertEqual(chosen, ("c", 103, (NOW - 7 * DAY, "run-c")))

    def test_six_days_is_enough_and_a_minute_less_is_not(self):
        self.assertEqual(promote.choose([("a", 2)], 1, lambda sha: (NOW - 6 * DAY, ""), NOW)[0], "a")
        self.assertIsNone(promote.choose([("a", 2)], 1, lambda sha: (NOW - 6 * DAY + 60, ""), NOW))

    def test_nothing_at_or_below_stable_is_considered(self):
        asked = []
        def since(sha):
            asked.append(sha)
            return (NOW - 30 * DAY, "")
        self.assertIsNone(promote.choose([("c", 103), ("b", 102)], 103, since, NOW))
        self.assertEqual(asked, [], "a build stable already has, or an older one, is never looked up")

    def test_untested_builds_never_qualify(self):
        self.assertIsNone(promote.choose([("b", 102), ("a", 101)], 100, lambda sha: None, NOW))

    def test_a_named_commit_needs_its_test_and_nothing_newer_on_stable(self):
        found = (NOW, "run")
        self.assertEqual(promote.check_named("a", 640, 638, found), ("a", 640, found))
        # Its own build again: finishes or re-checks an earlier promotion.
        self.assertEqual(promote.check_named("a", 640, 640, found), ("a", 640, found))
        with self.assertRaisesRegex(RuntimeError, "passed iso-net"):
            promote.check_named("a", 640, 638, None)
        with self.assertRaisesRegex(RuntimeError, "newer core"):
            promote.check_named("a", 640, 641, found)


SHA = "1ff48b13e776a043c548ebc50612ee356214dbed"


def run(run_id, path="packages.yml@refs/heads/main", event="push", sha=SHA):
    return {"id": run_id, "path": path, "event": event, "head_sha": sha, "head_branch": "main",
            "html_url": f"https://git.subcult.tv/subculture-collective/subarchy/actions/runs/{run_id}"}


def job(name, conclusion="success", status="completed", completed="2026-11-28T21:28:58Z", sha=SHA):
    return {"name": name, "status": status, "conclusion": conclusion, "completed_at": completed, "head_sha": sha}


class Evidence(unittest.TestCase):
    def evidence(self, runs, jobs):
        asked = []
        def api(path, token):
            asked.append(path)
            self.assertEqual(token, "job-token")
            if path.startswith("/actions/runs?"):
                return {"workflow_runs": runs, "total_count": len(runs)}
            return {"jobs": jobs[int(path.split("/")[3])], "total_count": 3}
        with patch.object(promote, "get_json", side_effect=api):
            return promote.evidence(SHA, "job-token"), asked

    def test_a_passing_main_run_gives_its_publish_time(self):
        found, asked = self.evidence([run(23570)], {23570: [
            job("build", completed="2026-11-28T21:25:35Z"),
            job("publish", completed="2026-11-28T21:28:58Z"),
            job("iso-net", completed="2026-11-28T22:04:10Z"),
        ]})
        self.assertEqual(found, (promote.timestamp("2026-11-28T21:28:58Z"),
                                 "https://git.subcult.tv/subculture-collective/subarchy/actions/runs/23570"))
        self.assertEqual(asked[0], f"/actions/runs?event=push&head_sha={SHA}&limit=50")

    def test_a_failed_running_or_missing_iso_net_is_no_test(self):
        for jobs in ([job("publish"), job("iso-net", conclusion="failure")],
                     [job("publish"), job("iso-net", status="in_progress", conclusion="")],
                     [job("publish"), job("iso-net", conclusion="cancelled")],
                     [job("publish")],
                     [job("publish", conclusion="failure"), job("iso-net")],
                     [job("publish"), job("iso-net", sha="0" * 40)]):
            with self.subTest(jobs=jobs):
                self.assertIsNone(self.evidence([run(1)], {1: jobs})[0])

    def test_other_workflows_and_refs_do_not_count(self):
        # iso.yml's net job on a tag or a branch runs the same steps, but the
        # test that qualifies a build is the main push run that published it.
        runs = [run(1, path="iso.yml@refs/tags/v0.0.0"), run(2, path="iso.yml@refs/heads/main", event="workflow_dispatch"),
                run(3, path="packages.yml@refs/tags/v0.0.0"), run(4, path="verify.yml@refs/heads/main"),
                run(5, sha="0" * 40)]
        passing = [job("publish"), job("net"), job("iso-net")]
        found, asked = self.evidence(runs, {i: passing for i in range(1, 6)})
        self.assertIsNone(found)
        self.assertEqual(len(asked), 1, "jobs are read only for main push runs of packages.yml for this commit")

    def test_a_rerun_that_passed_counts_from_its_publish(self):
        found, _ = self.evidence([run(2), run(1)], {
            2: [job("publish", completed="2026-11-29T10:00:00Z"), job("iso-net")],
            1: [job("publish", completed="2026-11-28T10:00:00Z"), job("iso-net", conclusion="failure")],
        })
        self.assertEqual(found[0], promote.timestamp("2026-11-29T10:00:00Z"))

    def test_the_api_token_goes_in_a_header(self):
        response = MagicMock()
        response.__enter__.return_value = io.BytesIO(b'{"workflow_runs": []}')
        with patch.object(promote.urllib.request, "urlopen", return_value=response) as request:
            self.assertEqual(promote.get_json("/actions/runs?head_sha=x", "job-token"), {"workflow_runs": []})
        sent = request.call_args.args[0]
        self.assertEqual(sent.get_header("Authorization"), "token job-token")
        self.assertNotIn("job-token", sent.full_url)


def desc(name, version, filename, sha256):
    return f"%FILENAME%\n{filename}\n\n%NAME%\n{name}\n\n%VERSION%\n{version}\n\n%SHA256SUM%\n{sha256}\n\n%ARCH%\nx86_64\n"


class Database(unittest.TestCase):
    def test_entries_from_the_signed_database(self):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as tar:
            for name, version in (("subarchy", "0.0.0-641"), ("nvidia-580xx-utils", "580.196.07-2")):
                data = desc(name, version, f"{name}-{version}-x86_64.pkg.tar.zst", "ab" * 32).encode()
                info = tarfile.TarInfo(f"{name}-{version}/desc")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        response = MagicMock()
        response.__enter__.return_value.read.return_value = out.getvalue()
        with patch.object(promote.publisher.urllib.request, "urlopen", return_value=response) as request:
            listed = promote.entries("stable")
        self.assertIn("/stable/x86_64/subarchy.db?ci-check=", request.call_args.args[0].full_url)
        self.assertEqual(listed["subarchy"], ("0.0.0-641", "subarchy-0.0.0-641-x86_64.pkg.tar.zst", "ab" * 32))
        self.assertEqual(listed["nvidia-580xx-utils"][0], "580.196.07-2")

    def test_release_of_the_core(self):
        self.assertEqual(promote.release_of("0.0.0-641"), 641)
        self.assertEqual(promote.release_of("1:0.0.0-641"), 641)
        self.assertEqual(promote.release_of("0.0.0-641.1"), 641)
        self.assertEqual(promote.release_of(""), 0)

    def test_file_names(self):
        self.assertEqual(promote.split("subarchy-keyring-20261108-1-any.pkg.tar.zst"), ("subarchy-keyring", "20261108-1"))
        self.assertEqual(promote.split("lib32-nvidia-580xx-utils-2:580.196.07-3-x86_64.pkg.tar.zst"),
                         ("lib32-nvidia-580xx-utils", "2:580.196.07-3"))


CORE = "subarchy-0.0.0-660-x86_64.pkg.tar.zst"
YAY = "yay-13.1.0-3-x86_64.pkg.tar.zst"
PULT = "pult-0.4.1.r2.g7a703f1-2-x86_64.pkg.tar.zst"
CONTENT = {CORE: b"core 660", YAY: b"yay -3", PULT: b"pult -2"}


def digest(name):
    return hashlib.sha256(CONTENT[name]).hexdigest()


def listing(*names, override=None):
    out = {}
    for name in names:
        pkgname, version = promote.split(name)
        out[pkgname] = (version, name, digest(name))
    out.update(override or {})
    return out


class Copy(unittest.TestCase):
    """copy() against fakes: edge serves CONTENT with good signatures unless told otherwise."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name)
        self.uploads = []
        self.bad_signature = set()
        self.edge = listing(YAY, PULT)
        self.stable = [listing(YAY, override={"subarchy": ("0.0.0-641", "subarchy-0.0.0-641-x86_64.pkg.tar.zst", "00")})]

    def tearDown(self):
        self.temp.cleanup()

    def copy(self, names=(CORE, YAY, PULT), release=660, after=None):
        return self._copy_with(names, release, after)

    def _copy_with(self, names=(CORE, YAY, PULT), release=660, after=None, publish=None):
        def fetch(channel, name, dest):
            self.assertEqual(channel, "edge")
            if name not in CONTENT:
                raise promote.Missing(f"edge does not serve {name}")
            dest.write_bytes(CONTENT[name])
            dest.with_name(dest.name + ".sig").write_bytes(b"sig")
        reads = iter(self.stable + [after if after is not None else listing(CORE, YAY, PULT)])
        def entries(channel):
            return self.edge if channel == "edge" else next(reads)
        def default_publish(path, channel, token, listed):
            self.assertEqual((channel, token), ("stable", "package-token"))
            self.uploads.append(path.name)
        publish = publish or default_publish
        with patch.object(promote, "fetch", side_effect=fetch), \
                patch.object(promote, "verify", side_effect=lambda sig, path: path.name not in self.bad_signature), \
                patch.object(promote, "entries", side_effect=entries), \
                patch.object(promote, "vercmp", side_effect=lambda a, b: (a > b) - (a < b)), \
                patch.object(promote.publisher, "published", return_value=set()), \
                patch.object(promote.publisher, "publish", side_effect=publish), \
                contextlib.redirect_stderr(io.StringIO()):
            return promote.copy(release, list(names), self.work, "package-token")

    def test_uploads_what_stable_lacks_with_the_core_last(self):
        targets = self.copy()
        self.assertEqual(self.uploads, [PULT, CORE], "yay is already on stable; the core goes last")
        self.assertEqual(targets, ["subarchy=0.0.0-660", "yay=13.1.0-3", "pult=0.4.1.r2.g7a703f1-2"])

    def test_upload_progress_stays_off_stdout(self):
        # The real publish() prints "published: stable/<file>"; the workflow
        # hands copy's stdout to pacman as targets, so only copy's return
        # value may reach it.
        out = io.StringIO()
        def noisy(path, channel, token, listed):
            print(f"published: {channel}/{path.name}")
            self.uploads.append(path.name)
        with contextlib.redirect_stdout(out):
            targets = self._copy_with(publish=noisy)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(self.uploads, [PULT, CORE])
        self.assertTrue(all("=" in t and " " not in t for t in targets))

    def test_a_rerun_after_a_full_promotion_uploads_nothing(self):
        self.stable = [listing(CORE, YAY, PULT)]
        self.copy()
        self.assertEqual(self.uploads, [])

    def refuses(self, pattern, **kwargs):
        with self.assertRaisesRegex(RuntimeError, pattern):
            self.copy(**kwargs)
        self.assertEqual(self.uploads, [], "nothing may reach stable before every check passed")

    def test_a_bad_edge_signature_stops_everything(self):
        self.bad_signature = {CORE}
        self.refuses("valid registry signature")

    def test_a_file_edge_does_not_serve_stops_everything(self):
        self.refuses("edge does not serve", names=(CORE, YAY, "missing-1.0-1-any.pkg.tar.zst"))

    def test_a_debug_package_the_build_did_not_make_is_left_out(self):
        # makepkg --packagelist names subarchy-keyring-debug-... although the
        # keyring has no symbols to make one from (seen 2026-11-28).
        debug = "yay-debug-13.1.0-3-x86_64.pkg.tar.zst"
        targets = self.copy(names=(CORE, YAY, PULT, debug))
        self.assertEqual(targets, ["subarchy=0.0.0-660", "yay=13.1.0-3", "pult=0.4.1.r2.g7a703f1-2"])
        self.assertEqual(self.uploads, [PULT, CORE])

    def test_a_debug_package_edge_has_is_promoted(self):
        debug = "yay-debug-13.1.0-3-x86_64.pkg.tar.zst"
        with patch.dict(CONTENT, {debug: b"yay debug"}):
            self.copy(names=(CORE, YAY, debug), after=listing(CORE, YAY, debug))
        self.assertEqual(self.uploads, [debug, CORE])

    def test_another_hash_on_stable_stops_everything(self):
        self.stable = [listing(YAY, override={"yay": ("13.1.0-3", YAY, "ff" * 32)})]
        self.refuses("SHA-256")

    def test_another_hash_in_edges_database_stops_everything(self):
        self.edge = listing(YAY, override={"pult": ("0.4.1.r2.g7a703f1-2", PULT, "ff" * 32)})
        self.refuses("edge's database")

    def test_a_newer_version_on_stable_stops_everything(self):
        self.stable = [listing(YAY, override={"pult": ("0.4.1.r2.g7a703f1-3", "pult-0.4.1.r2.g7a703f1-3-x86_64.pkg.tar.zst", "aa")})]
        self.refuses("newer than this build")

    def test_a_file_over_the_upload_limit_names_the_manual_route(self):
        with patch.object(promote, "UPLOAD_LIMIT", 6):
            self.refuses("100 MB.*origin")

    def test_the_list_must_hold_the_commits_main_core(self):
        self.refuses("main build of release 661", release=661)
        self.refuses("main build", names=(YAY, PULT))
        self.refuses("not a package file", names=(CORE, "../yay.pkg.tar.zst"))
        self.refuses("repeats", names=(CORE, YAY, YAY))

    def test_a_release_build_is_never_promoted(self):
        # A tag's N.1 is never published (#278); stable gets main's N.
        release = "subarchy-0.0.0-660.1-x86_64.pkg.tar.zst"
        with patch.dict(CONTENT, {release: b"release"}):
            self.refuses("main build", names=(release, YAY))

    def test_stable_must_list_the_files_afterwards(self):
        after = listing(YAY, PULT, override={"subarchy": ("0.0.0-641", "subarchy-0.0.0-641-x86_64.pkg.tar.zst", "00")})
        with self.assertRaisesRegex(RuntimeError, f"does not list {CORE}"):
            self.copy(after=after)


class Guards(unittest.TestCase):
    def test_only_a_dispatch_on_main_runs(self):
        for event, ref in (("push", "refs/heads/main"), ("workflow_dispatch", "refs/heads/topic"),
                           ("workflow_dispatch", "refs/tags/v0.0.0"), ("schedule", "refs/heads/main")):
            for argv in (["pick"], ["copy", SHA, "build/promote"]):
                with self.subTest(event=event, ref=ref, argv=argv), patch.dict(os.environ, {
                    "GITHUB_EVENT_NAME": event, "GITHUB_REF": ref, "GITEA_TOKEN": "t", "SUBARCHY_PACKAGE_TOKEN": "t",
                }, clear=True), patch.object(promote.urllib.request, "urlopen") as request:
                    with self.assertRaisesRegex(SystemExit, "promote.yml"):
                        promote.main(argv)
                    request.assert_not_called()

    def test_each_step_needs_its_own_token(self):
        for argv, missing in ((["pick"], "GITEA_TOKEN"), (["copy", SHA, "build/promote"], "SUBARCHY_PACKAGE_TOKEN")):
            with self.subTest(argv=argv), patch.dict(os.environ, {
                "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/main",
            }, clear=True), patch.object(promote.urllib.request, "urlopen") as request:
                with self.assertRaisesRegex(SystemExit, missing):
                    promote.main(argv)
                request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
