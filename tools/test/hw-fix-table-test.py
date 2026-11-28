#!/usr/bin/env python3
"""The hardware-fix table in docs/review/release-notes-0.0.0.md matches the
catalogue in internal/hw/fixes.go (#357). The table is generated; this fails
when it is stale. `--write` regenerates it (make hw-fix-table)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "docs" / "review" / "release-notes-0.0.0.md"
BEGIN = "<!-- BEGIN GENERATED hw-fixes: `subcult hw fixes --all --markdown`; do not edit by hand -->"
END = "<!-- END GENERATED hw-fixes -->"
REGENERATE = "make hw-fix-table"


def generate() -> str:
    return subprocess.run(
        ["go", "run", "./cmd/subcult-hw", "fixes", "--all", "--markdown"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout


def main() -> int:
    text = NOTES.read_text()
    head, sep, rest = text.partition(BEGIN)
    old, sep2, tail = rest.partition(END)
    if not sep or not sep2:
        print(f"{NOTES.relative_to(ROOT)}: generated-block markers missing", file=sys.stderr)
        return 1
    new = "\n" + generate() + "\n"
    if "--write" in sys.argv[1:]:
        NOTES.write_text(head + BEGIN + new + END + tail)
        return 0
    if old != new:
        print(f"{NOTES.relative_to(ROOT)}: the hardware-fix table is stale; run `{REGENERATE}` and commit the result", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
