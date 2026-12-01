#!/usr/bin/env python3
"""The release key's public file and the fingerprint written about it (#263).

packaging/release-key/subarchy-release.asc is the public half of the owner's
release key, which signs each release's SHA256SUMS. Downloaders compare its
fingerprint with the one in the docs and the release notes. This fails when
the file holds anything but one public key, or when a doc below does not
give that key's fingerprint."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEY = ROOT / "packaging" / "release-key" / "subarchy-release.asc"
DOCS = (
    "docs/key-rotation.md",
    "docs/release-procedure.md",
    "docs/review/release-notes-0.0.0.md",
    "docs/decisions/0025-package-repository.md",
)


def main() -> int:
    if not shutil.which("gpg"):
        print("release-key-test: gpg not installed, skipped")
        return 0
    with tempfile.TemporaryDirectory() as home:
        out = subprocess.run(
            ["gpg", "--homedir", home, "--batch", "--show-keys", "--with-colons", str(KEY)],
            capture_output=True, text=True, check=True,
        ).stdout
    records = [line.split(":") for line in out.splitlines()]
    kinds = [r[0] for r in records]
    errors = []
    if "sec" in kinds or "ssb" in kinds:
        errors.append(f"{KEY.relative_to(ROOT)} holds a secret key; remove it from history and rotate the key")
    if kinds.count("pub") != 1:
        errors.append(f"{KEY.relative_to(ROOT)} holds {kinds.count('pub')} public keys, expected 1")
    fpr = next((r[9] for r in records if r[0] == "fpr"), "")
    if len(fpr) != 40:
        errors.append(f"no fingerprint read from {KEY.relative_to(ROOT)}")
    for doc in DOCS:
        text = (ROOT / doc).read_text()
        if fpr and fpr not in text.replace(" ", "").replace("\n", ""):
            errors.append(f"{doc} does not give the release key's fingerprint {fpr}")
    for e in errors:
        print(f"release-key-test: {e}", file=sys.stderr)
    if not errors:
        print(f"release-key-test: ok ({fpr})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
