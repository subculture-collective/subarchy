#!/usr/bin/env python3
"""The origin-header sweep (#283, #261 d2), kept from drifting.

LICENSES/origin-files.tsv lists every tracked file outside docs/ and LICENSES/ that names
Omarchy or a rice port, with how it stands. This fails when a file that
names Omarchy is not listed, when a listed file is gone, when a `header`
file's first lines lose the pointer to the full MIT notice, or when an
`attributed` file stops naming the licence."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "LICENSES" / "origin-files.tsv"
NAMES = re.compile(r"omarchy|rice port|subcult-omarchy-rice|omacom|basecamp", re.I)
# docs/ only discusses Omarchy; LICENSES/ holds the notices themselves.
SKIP = ("docs/", "LICENSES/", "tools/test/origin-headers-test.py")
DISPOSITIONS = {"header", "attributed", "behaviour", "rice-port", "own-plugin", "reference"}
POINTER = "LICENSES/Omarchy-MIT.txt"


def listed() -> dict[str, str]:
    rows = {}
    for line in LIST.read_text().splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("path\t"):
            continue
        cells = line.split("\t")
        if len(cells) != 3 or cells[1] not in DISPOSITIONS:
            sys.exit(f"origin-headers-test: bad row in {LIST.name}: {line!r}")
        if cells[0] in rows:
            sys.exit(f"origin-headers-test: {cells[0]} is listed twice")
        rows[cells[0]] = cells[1]
    return rows


def main() -> int:
    rows = listed()
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split("\n")
    errors = []
    naming = set()
    for path in filter(None, tracked):
        if path.startswith(SKIP) or not (ROOT / path).is_file():
            continue
        try:
            text = (ROOT / path).read_text()
        except UnicodeDecodeError:
            continue
        if NAMES.search(text):
            naming.add(path)
            if path not in rows:
                errors.append(f"{path} names Omarchy or a rice port but is not in {LIST.name}")
        if rows.get(path) == "header" and POINTER not in "\n".join(text.splitlines()[:6]):
            errors.append(f"{path}: the first lines must point at {POINTER}")
        if rows.get(path) == "attributed" and "MIT" not in text:
            errors.append(f"{path}: marked attributed but does not name the MIT licence")
    for path in sorted(set(rows) - naming):
        errors.append(f"{path} is listed but no longer names Omarchy or a rice port; remove the row")
    for e in errors:
        print(f"origin-headers-test: {e}", file=sys.stderr)
    if not errors:
        print(f"origin-headers-test: {len(rows)} files that name Omarchy or a rice port are listed; header files point at {POINTER}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
