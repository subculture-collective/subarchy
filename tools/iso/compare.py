#!/usr/bin/env python3
"""Compare two images built from the same inputs, and name the first layer that
differs (#381). iso/README.md, "Compare two builds", says how to make the two.

The manifests beside the images (manifest.py) must agree on every input. The
core package and the database that lists it are built by build.sh, so a
difference there is a result, not an input. Layers are compared in the order
the build makes them: a difference in one shows in every later one.

Exit status: 0 no layer differs, 1 a layer differs, 2 not comparable.
Needs bsdtar (libarchive) and unsquashfs; no root.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
import tempfile

BUILT = re.compile(r"subarchy-\d.*\.pkg\.tar\.\w+|subarchy\.db")
SQUASHFS = "subarchy/x86_64/airootfs.sfs"
BOOT = re.compile(r"(EFI|loader|boot|subarchy/boot)/|shell\w*\.efi$")
ESP = bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b")  # C12A7328-F81F-11D2-BA4B-00A0C93EC93B
SECTOR = 2048
SHOWN = 20


def refuse(message):
    print(f"compare: {message}", file=sys.stderr)
    sys.exit(2)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def copy(source, length, *sinks):
    """Pass length bytes of a pipe to each sink."""
    while length:
        block = source.read(min(length, 1 << 20))
        if not block:
            refuse("an archive ended early")
        for sink in sinks:
            sink(block)
        length -= len(block)


class Reader:
    """A command's output; a command that fails ends the comparison."""

    def __init__(self, *command):
        self.command = command

    def __enter__(self):
        try:
            self.process = subprocess.Popen(self.command, stdout=subprocess.PIPE)
        except FileNotFoundError:
            refuse(f"{self.command[0]} not found")
        return self.process.stdout

    def __exit__(self, error, *_):
        if error:
            self.process.kill()
        else:
            while self.process.stdout.read(1 << 20):
                pass
        self.process.stdout.close()
        # An archive cut short is this command's failure too, not a difference.
        if (self.process.wait() and not error) or (error and issubclass(error, tarfile.TarError)):
            refuse(f"{self.command[0]} failed on {self.command[-1]}")


def archive(path, keep=None):
    """The members of a package or an ISO; the squashfs is also written to keep."""
    found = {}
    with Reader("bsdtar", "--format=pax", "-cf", "-", f"@{path}") as stream, \
            tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            digest = hashlib.sha256()
            if member.isreg():
                content = tar.extractfile(member)
                if keep and name == SQUASHFS:
                    with keep.open("wb") as file:
                        copy(content, member.size, digest.update, file.write)
                else:
                    copy(content, member.size, digest.update)
            found[name] = {"type": member.type, "contents": digest.hexdigest(), "target": member.linkname,
                           "mode": member.mode, "owner": (member.uid, member.gid), "time": member.mtime}
    return found


def live_root(path):
    """The files of a squashfs, from unsquashfs's pseudo file: a line per entry,
    then the contents of the regular files one after another."""
    found, contents, attributes = {}, [], {}
    with Reader("unsquashfs", "-pf", "-", str(path)) as stream:
        while (line := stream.readline()) != b"# START OF DATA - DO NOT MODIFY\n":
            if not line:
                refuse(f"unsquashfs listed no data for {path}")
            match = re.fullmatch(r"((?:\\.|[^\\ ])+) (\w) ?(.*)\n", line.decode(errors="surrogateescape"), re.S)
            if not match:
                continue
            name, kind, rest = match.groups()
            if kind == "x":
                attributes.setdefault(name, []).append(rest)
            elif kind == "L":
                found[name] = {"type": kind, "target": rest}
            else:
                time, mode, uid, gid, *more = rest.split(" ", 4)
                entry = found[name] = {"type": kind, "time": time, "mode": mode, "owner": (uid, gid)}
                if kind == "R":
                    length, offset, _ = map(int, more[0].split())
                    entry["contents"] = ""
                    if length:
                        contents.append((offset, length, entry))
                else:
                    entry["target"] = more
        stream.readline()
        position, digests = 0, {}
        for offset, length, entry in sorted(contents, key=lambda item: item[:2]):
            if offset not in digests:
                digest = hashlib.sha256()
                copy(stream, offset - position)
                copy(stream, length, digest.update)
                position = offset + length
                digests[offset] = digest.hexdigest()
            entry["contents"] = digests[offset]
    for name, values in attributes.items():
        found[name]["attributes"] = values
    return found


def outside_files(image):
    """Hashes of what an ISO holds outside its file tree: the EFI system
    partition, the system area and the volume descriptors."""
    parts = {}
    with image.open("rb") as file:
        area = file.read(16 * SECTOR)
        descriptors = b""
        while block := file.read(SECTOR):
            descriptors += block
            if block[0] == 255 or block[1:6] != b"CD001":
                break
        if area[512:520] == b"EFI PART":
            table, count, size = struct.unpack_from("<QII", area, 512 + 72)
            for index in range(count):
                file.seek(table * 512 + index * size)
                entry = file.read(size)
                if entry[:16] == ESP:
                    first, last = struct.unpack_from("<QQ", entry, 32)
                    digest = hashlib.sha256()
                    file.seek(first * 512)
                    copy(file, (last - first + 1) * 512, digest.update)
                    parts["EFI system partition"] = digest.hexdigest()
    parts["system area"] = hashlib.sha256(area).hexdigest()
    parts["volume descriptors"] = hashlib.sha256(descriptors).hexdigest()
    return parts


def differences(one, two):
    """A line per name whose entries differ, saying how."""
    found = []
    for name in sorted(one.keys() | two.keys()):
        a, b = one.get(name), two.get(name)
        if a is None or b is None:
            found.append(f"{name}: only in the {'second' if a is None else 'first'}")
        elif a != b:
            keys = sorted(key for key in a.keys() | b.keys() if a.get(key) != b.get(key)) \
                if isinstance(a, dict) else []
            found.append(f"{name}: {', '.join(keys)}" if keys else name)
    return found


def manifest(image):
    path = image.with_suffix(".manifest.json")
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as error:
        refuse(f"no manifest for {image}: {error}")


def split(recorded):
    """A manifest's inputs by name, and the hashes of what build.sh built."""
    inputs, built = {}, {}
    for key, value in recorded.items():
        for name, item in value.items() if isinstance(value, dict) else [("", value)]:
            label = f"{key}: {name}" if name else key
            if key != "builder_packages" and BUILT.fullmatch(name):
                built[name] = item
                item = "built here"
            inputs[label] = item
    return inputs, built


def package_contents(names, hashes, repos):
    """How the contents of the two builds' files of each package differ; None
    without the files, as when only the images were kept."""
    found = []
    for name in names:
        paths = [repo / name for repo in repos]
        for path, build in zip(paths, hashes):
            if not path.is_file() or sha256(path) != build[name]:
                print(f"compare: {path} is missing or not the file in the manifest; see --repo", file=sys.stderr)
                return None
        found += [f"{name}: {line}" for line in differences(*map(archive, paths))]
    return found


def image_layers(images):
    work = Path(os.environ.get("TMPDIR", "/var/tmp"))
    with tempfile.TemporaryDirectory(prefix="iso-compare-", dir=work) as directory:
        kept = [Path(directory) / name for name in ("first.sfs", "second.sfs")]
        trees = [archive(image, keep) for image, keep in zip(images, kept)]
        for image, tree in zip(images, trees):
            if SQUASHFS not in tree:
                refuse(f"{image} has no {SQUASHFS}")
        same_root = trees[0][SQUASHFS]["contents"] == trees[1][SQUASHFS]["contents"]
        yield "live root files", [] if same_root else differences(*map(live_root, kept))
    yield "squashfs", [] if same_root else [SQUASHFS]
    contents = [{name: entry["contents"] for name, entry in tree.items() if name != SQUASHFS} for tree in trees]
    outside = [outside_files(image) for image in images]
    esp = [{name: parts.pop(name) for name in ("EFI system partition",) if name in parts} for parts in outside]
    boot = [{name: value for name, value in tree.items() if BOOT.match(name)} for tree in contents]
    yield "boot files", differences(*boot) + differences(*esp)
    rest = [{name: entry if not BOOT.match(name) and name != SQUASHFS else dict(entry, contents="")
             for name, entry in tree.items()} for tree in trees]
    yield "ISO metadata", differences(*rest) + differences(*outside)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("images", nargs=2, type=Path, metavar="image.iso")
    parser.add_argument("--repo", action="append", type=Path,
                        help="a build's package directory, once per image (default: ../repo from the image)")
    args = parser.parse_args()
    repos = args.repo or [image.resolve().parent.parent / "repo" for image in args.images]
    if len(repos) != 2:
        parser.error("--repo goes once per image")

    recorded = [manifest(image) for image in args.images]
    (inputs, built), (other_inputs, other_built) = map(split, recorded)
    if inputs != other_inputs:
        for name in sorted(inputs.keys() | other_inputs.keys()):
            if inputs.get(name) != other_inputs.get(name):
                print(f"{name}: {inputs.get(name, 'absent')} / {other_inputs.get(name, 'absent')}", file=sys.stderr)
        refuse("the images were built from different inputs")
    print(f"same inputs: {recorded[0]['edition']}, commit {recorded[0]['source_commit']}")
    if recorded[0]["modified_files"]:
        print(f"changed from that commit in both, contents not recorded: {', '.join(recorded[0]['modified_files'])}")
    hashes = [sha256(image) for image in args.images]
    for image, digest in zip(args.images, hashes):
        print(f"{digest}  {image}")

    changed = differences(built, other_built)
    packages = [name for name in changed if name != "subarchy.db"]
    layers = [("package contents", package_contents(packages, (built, other_built), repos)),
              ("package files", changed)]
    if hashes[0] != hashes[1]:
        layers += [*image_layers(args.images), ("whole image", ["SHA-256"])]
    first = None
    for layer, lines in layers:
        print(f"{'unread' if lines is None else 'differs' if lines else 'same':8}{layer}")
        lines = lines or []
        for line in lines[:SHOWN]:
            print(f"          {line}")
        if len(lines) > SHOWN:
            print(f"          and {len(lines) - SHOWN} more")
        if lines and not first:
            first = layer
    if first:
        print(f"first differing layer: {first}")
        return 1
    print("the images are identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
