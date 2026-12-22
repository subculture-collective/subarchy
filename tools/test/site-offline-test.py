#!/usr/bin/env python3
"""The offline manual (#277): tools/site/offline.py turns site/ into a copy
whose local links all resolve on disk, with no root path left."""
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "site"))
import offline  # noqa: E402

REF = re.compile(r'\b(?:href|src)="([^"]*)"|url\("?([^")]*)"?\)')


class OfflineManual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dest = pathlib.Path(cls.tmp.name) / "manual"
        offline.convert(ROOT / "site", cls.dest)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def refs(self):
        for f in self.dest.rglob("*"):
            if f.suffix in (".html", ".css"):
                for m in REF.finditer(f.read_text()):
                    yield f, m.group(1) or m.group(2)

    def test_the_docs_and_their_files_are_copied(self):
        for page in ("docs/index.html", "docs/commands/index.html", "docs/keys/index.html", "style.css", "app.js"):
            self.assertTrue((self.dest / page).is_file(), page)
        self.assertFalse((self.dest / "sitemap.xml").exists())

    def test_every_local_link_resolves(self):
        checked = 0
        for f, ref in self.refs():
            self.assertFalse(ref.startswith("/"), f"{f.relative_to(self.dest)}: root path {ref}")
            if not ref or re.match(r"[a-z]+:", ref) or ref.startswith("#"):
                continue
            target = (f.parent / ref.split("#", 1)[0]).resolve()
            self.assertTrue(target.is_file(), f"{f.relative_to(self.dest)}: {ref} does not resolve")
            checked += 1
        self.assertGreater(checked, 500)

    def test_a_directory_link_gets_its_index(self):
        self.assertEqual(offline.local("/docs/install/#printers", self.dest / "docs" / "keys" / "index.html", self.dest),
                         "../install/index.html#printers")
        self.assertEqual(offline.local("/style.css?v=1", self.dest / "index.html", self.dest), "style.css")


if __name__ == "__main__":
    unittest.main()
