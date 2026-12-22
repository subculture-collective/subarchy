#!/usr/bin/env python3
"""Tests for tools/ci/security-advisories.py (#291), on small made-up
databases and tracker data; nothing is downloaded."""
import importlib.util
import io
import json
import pathlib
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sa", ROOT / "tools" / "ci" / "security-advisories.py")
sa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sa)


def db(packages):
    """A gzip tar repository database from {name: (version, depends, provides, base)}."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, (version, depends, provides, base) in packages.items():
            text = f"%NAME%\n{name}\n\n%BASE%\n{base or name}\n\n%VERSION%\n{version}\n\n"
            if depends:
                text += "%DEPENDS%\n" + "\n".join(depends) + "\n\n"
            if provides:
                text += "%PROVIDES%\n" + "\n".join(provides) + "\n\n"
            data = text.encode()
            info = tarfile.TarInfo(f"{name}-{version}/desc")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


CORE = db({
    "base": ("3-2", ["openssl>=3", "sh"], [], None),
    "bash": ("5.2-1", [], ["sh"], None),
    "openssl": ("3.4.0-1", [], [], None),
    "libfoo": ("1.0-1", [], [], "foo"),
    "unrelated": ("1.0-1", [], [], None),
})
GROUPS = [
    {"name": "AVG-1", "packages": ["openssl"], "status": "Fixed", "severity": "High", "affected": "3.3.0-1",
     "fixed": "3.4.1-1", "issues": ["CVE-1"], "type": "remote code execution"},
    {"name": "AVG-2", "packages": ["foo"], "status": "Fixed", "severity": "Critical", "affected": "1.0-1",
     "fixed": "1:0.9-1", "issues": [], "type": "x"},
    {"name": "AVG-3", "packages": ["unrelated"], "status": "Fixed", "severity": "Critical", "affected": "1.0-1",
     "fixed": "2.0-1", "issues": [], "type": "x"},
    {"name": "AVG-4", "packages": ["bash"], "status": "Fixed", "severity": "High", "affected": "5.3-1",
     "fixed": "5.3-2", "issues": [], "type": "x"},
    {"name": "AVG-5", "packages": ["bash"], "status": "Not affected", "severity": "High", "affected": "5.2-1",
     "fixed": "5.9-1", "issues": [], "type": "x"},
    {"name": "AVG-6", "packages": ["bash"], "status": "Vulnerable", "severity": "High", "affected": "5.2-1",
     "fixed": None, "issues": [], "type": "x"},
]


class Vercmp(unittest.TestCase):
    def test_like_pacman(self):
        for a, b, want in [("1.0-1", "1.0-2", -1), ("1.0.1-1", "1.0-9", 1), ("1.0rc1-1", "1.0-1", -1),
                           ("1:0.9-1", "2.0-1", 1), ("2.0-1", "2.0-1", 0), ("6.1.6.zen1-1", "6.2-1", -1),
                           ("9.1p1-3", "9.2p1-1", -1)]:
            self.assertEqual(sa.vercmp(a, b), want, (a, b))


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        (root / "install" / "packages").mkdir(parents=True)
        (root / "install" / "packages" / "base.txt").write_text("# comment\nbase\nlibfoo  # inline\nsubarchy\n")
        (root / "default" / "pacman").mkdir(parents=True)
        (root / "default" / "pacman" / "snapshot").write_text("2026/12/20\n")
        self.root = root
        self.urls = []

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, url):
        self.urls.append(url)
        if url == sa.TRACKER:
            return json.dumps(GROUPS).encode()
        return CORE if url.endswith("/core.db") else db({})

    def test_reports_fixes_the_snapshot_lacks_in_installed_packages(self):
        packages = sa.parse_db(CORE)
        installed = sa.closure(sa.install_list(self.root), packages)
        self.assertEqual(installed, {"base", "bash", "openssl", "libfoo"})
        rows = sa.missing_fixes(GROUPS, packages, installed)
        # AVG-1: openssl 3.4.0 < 3.4.1. AVG-2: by pkgbase, epoch newer.
        # Not: AVG-3 (not installed), AVG-4 (older than affected),
        # AVG-5 (not affected), AVG-6 (no fix yet).
        self.assertEqual([(r["group"], r["package"]) for r in rows], [("AVG-2", "libfoo"), ("AVG-1", "openssl")])

    def test_dry_run_reads_the_pinned_snapshot_and_writes_nothing(self):
        calls = []
        code = sa.main(["--dry-run", "--root", str(self.root)], get=self.get, call=lambda *a: calls.append(a))
        self.assertEqual(code, 0)
        self.assertIn("https://archive.archlinux.org/repos/2026/12/20/core/os/x86_64/core.db", self.urls)
        self.assertEqual(calls, [])

    def test_issue_is_opened_then_closed(self):
        issues = []

        def call(method, path, token, body=None):
            if method == "GET":
                return [i for i in issues if i["state"] == "open"]
            if method == "POST" and path.endswith("/issues"):
                issues.append({"number": 7, "title": body["title"], "body": body["body"], "state": "open"})
                return issues[-1]
            if method == "PATCH" and body.get("state") == "closed":
                issues[0]["state"] = "closed"
            return {}

        env = mock.patch.dict("os.environ", {"GH_TOKEN": "t", "GH_REPO": "o/r"})
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(sa.main(["--root", str(self.root)], get=self.get, call=call), 0)
        self.assertEqual(issues[0]["title"], sa.TITLE)
        self.assertIn("AVG-1", issues[0]["body"])
        fixed = [dict(g, fixed="1.0-1") for g in GROUPS]
        tracker = json.dumps(fixed).encode()
        self.assertEqual(sa.main(["--root", str(self.root)],
                                 get=lambda u: tracker if u == sa.TRACKER else self.get(u), call=call), 0)
        self.assertEqual(issues[0]["state"], "closed")


if __name__ == "__main__":
    unittest.main()
