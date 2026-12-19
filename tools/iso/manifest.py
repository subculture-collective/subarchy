#!/usr/bin/env python3
"""Write the input manifest of one ISO (#376); tools/iso/build.sh runs it.

It records what a rebuilder needs: the source commit and its time, the Arch
snapshot, the builder's packages, and the SHA-256 of the repository databases
and of every package file that went into the image. Nothing in it depends on
when or where the build ran, so two builds of one commit can be compared.
A missing or empty part fails the build and leaves no manifest.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def fail(message):
    sys.exit(f"manifest: {message}")


def sha256(path):
    if not path.is_file() or not path.stat().st_size:
        fail(f"{path} is missing or empty")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def lines(*command):
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE).stdout.splitlines()


def package_file(name, version, directories):
    """The file pacman installed: the first cache that holds it."""
    for directory in directories:
        for arch in ("x86_64", "any"):
            for compression in ("zst", "xz"):
                path = directory / f"{name}-{version}-{arch}.pkg.tar.{compression}"
                if path.is_file():
                    return path
    fail(f"no file for {name} {version} in {', '.join(map(str, directories))}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--edition", required=True, choices=("full", "net"))
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--pkglist", required=True, type=Path, help="the live root's packages")
    parser.add_argument("--database", required=True, action="append", type=Path)
    parser.add_argument("--cache", required=True, action="append", type=Path,
                        help="where the live root's package files are, first match wins")
    parser.add_argument("--repository", type=Path, help="the package repository on the full image")
    args = parser.parse_args()
    args.output.unlink(missing_ok=True)
    if (args.edition == "full") != bool(args.repository):
        fail("--repository goes with the full image, and only with it")

    live = [package_file(*line.split(), args.cache) for line in args.pkglist.read_text().splitlines()]
    manifest = {
        "source_commit": "".join(lines("git", "-C", ROOT, "rev-parse", "HEAD")),
        # Not in the commit, so a rebuild needs to know. CI's own version
        # stamp (tools/ci/set-core-version.sh) shows here.
        "modified_files": sorted(lines("git", "-C", ROOT, "diff", "--name-only", "HEAD")
                                 + lines("git", "-C", ROOT, "ls-files", "--others", "--exclude-standard")),
        "source_date_epoch": int(os.environ["SOURCE_DATE_EPOCH"]),
        "edition": args.edition,
        "arch_snapshot": args.snapshot,
        "builder_packages": dict(line.split() for line in lines("pacman", "-Q")),
        "repository_databases": {path.name: sha256(path) for path in args.database},
        "live_packages": {path.name: sha256(path) for path in live},
    }
    if args.repository:
        manifest["repository_packages"] = {path.name: sha256(path)
                                           for path in args.repository.glob("*.pkg.tar.*")}
    # modified_files alone may be empty: a clean checkout.
    empty = [key for key, value in manifest.items() if value in ("", {}) and key != "modified_files"]
    if empty:
        fail(f"empty: {', '.join(empty)}")
    if "archiso" not in manifest["builder_packages"]:
        fail("the builder's packages do not include archiso")
    args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
