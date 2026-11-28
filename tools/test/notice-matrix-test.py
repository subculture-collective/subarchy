#!/usr/bin/env python3
"""packaging/notice-matrix.tsv against the recipes it describes (#283).

Every package output of every recipe under packaging/ has exactly one row;
each notice the row lists is named in that recipe; a gap row says why. The
matrix is read back from a real installed system by tools/iso/install-test.py."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "iso"))
import vmlib

MATRIX = ROOT / "packaging" / "notice-matrix.tsv"
RECIPES = sorted((ROOT / "packaging").glob("*/PKGBUILD")) + sorted((ROOT / "packaging" / "aur").glob("*/PKGBUILD"))


def outputs(text: str) -> list[str]:
    """The package names a recipe builds: pkgname, as a string or an array."""
    simple = dict(re.findall(r"(?m)^(_\w+)=[\"']?([\w.-]+)[\"']?\s*$", text))
    value = re.search(r"(?m)^pkgname=(.+)$", text).group(1).strip()
    names = re.findall(r"[\"']([^\"']+)[\"']", value) or [value]
    return [re.sub(r"\$\{?(\w+)\}?", lambda m: simple[m.group(1)], n) for n in names]


class NoticeMatrix(unittest.TestCase):
    rows = vmlib.load_notice_matrix(MATRIX.read_text())

    def test_one_row_per_recipe_output(self):
        built = {}
        for recipe in RECIPES:
            for name in outputs(recipe.read_text()):
                built[name] = recipe
        self.assertEqual(sorted(built), sorted(r["package"] for r in self.rows))

    def test_listed_notices_are_in_the_recipe(self):
        recipes = {}
        for recipe in RECIPES:
            for name in outputs(recipe.read_text()):
                recipes[name] = recipe.read_text()
        for row in self.rows:
            for path in vmlib.notice_paths(row):
                self.assertIn(Path(path).name, recipes[row["package"]], f"{row['package']}: {path}")
                directory = Path(path).parent.name
                if row["package"] not in ("nvidia-580xx-utils", "ufw-docker"):
                    self.assertEqual(directory, row["package"], f"{row['package']}: {path}")

    def test_core_notice_texts_exist_in_licenses(self):
        core = next(r for r in self.rows if r["package"] == "subarchy")
        for path in vmlib.notice_paths(core):
            name = Path(path).name
            if name not in ("LICENSE", "DepartureMono-OFL.txt"):
                self.assertTrue((ROOT / "LICENSES" / name).is_file(), name)

    def test_a_gap_says_what_is_missing(self):
        for row in self.rows:
            if row["status"] == "gap":
                self.assertTrue(row["note"].strip(), f"{row['package']}: a gap needs a note")
            self.assertTrue(row["source"].strip() and row["licence"].strip())

    def test_the_k1_rulings_are_recorded(self):
        accepted = {r["package"] for r in self.rows if r["accepted"] != "-"}
        self.assertTrue({"displaylink", "nvidia-580xx-utils", "opencl-nvidia-580xx", "nvidia-580xx-dkms",
                         "lib32-nvidia-580xx-utils", "lib32-opencl-nvidia-580xx", "claude-code"} <= accepted)


if __name__ == "__main__":
    unittest.main()
