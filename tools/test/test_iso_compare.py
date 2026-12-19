#!/usr/bin/env python3
"""Run tools/iso/compare.py on small stand-in images (#381). An image here is
the area an ISO keeps outside its file tree, then a tar of the tree; the
squashfs in it is the text unsquashfs -pf would print. No root or Arch."""

import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CORE = "subarchy-0.0.0-695-x86_64.pkg.tar.zst"
SFS = "subarchy/x86_64/airootfs.sfs"
OUTSIDE = 128 * 512  # bytes before the tar

STUBS = {
    # bsdtar --format=pax -cf - @FILE
    "bsdtar": f'f=${{!#}}; f=${{f#@}}; case $f in *.iso) tail -c +{OUTSIDE + 1} "$f" ;; *) cat "$f" ;; esac',
    # unsquashfs -pf - FILE
    "unsquashfs": 'cat "$3"',
}


def tar(files, times=None):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as archive:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size, member.mtime = len(data), (times or {}).get(name, 1700000000)
            archive.addfile(member, io.BytesIO(data))
    return out.getvalue()


def squashfs(files, modes=None):
    listing, data = "/ D 1700000000 755 0 0\nbin S 1700000000 777 0 0 usr/bin\n", b""
    for name, content in files.items():
        listing += f"{name} R 1700000000 {(modes or {}).get(name, 644)} 0 0 {len(content)} {len(data)} 0\n"
        listing += f"{name} x security.capability=0s\n"
        data += content
    return (listing + "#\n# START OF DATA - DO NOT MODIFY\n#\n").encode() + data


def outside(esp=b"esp", label=b"SUBARCHY"):
    """A GPT whose one partition is an EFI system partition, and one descriptor."""
    area = bytearray(OUTSIDE)
    area[512:520] = b"EFI PART"
    struct.pack_into("<QII", area, 512 + 72, 2, 1, 128)
    area[1024:1040] = bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b")
    struct.pack_into("<QQ", area, 1024 + 32, 100, 101)
    area[100 * 512:100 * 512 + len(esp)] = esp
    area[16 * 2048:16 * 2048 + 6] = b"\xffCD001"
    area[16 * 2048 + 40:16 * 2048 + 40 + len(label)] = label
    return bytes(area)


class Compare(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="iso compare ")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        (self.work / "bin").mkdir()
        for name, body in STUBS.items():
            path = self.work / "bin" / name
            path.write_text(f"#!/usr/bin/env bash\n{body}\n")
            path.chmod(0o755)
        self.images = [self.build("one"), self.build("two")]

    def build(self, name, package=None, root=None, modes=None, boot=b"initramfs", times=None, area=None, **inputs):
        """One build's image, manifest and package, as build.sh leaves them."""
        directory = self.work / name
        for part in ("iso", "repo"):
            (directory / part).mkdir(parents=True, exist_ok=True)
        package = package or tar({".BUILDINFO": b"builddir = /b\n", "usr/bin/subcult": b"elf"})
        (directory / "repo" / CORE).write_bytes(package)
        image = directory / "iso/subarchy-net.iso"
        tree = {"subarchy/boot/x86_64/initramfs-linux-zen.img": boot,
                SFS: squashfs(root or {"etc/hosts": b"hosts", "etc/empty": b"", "etc/with\\ space": b"text"}, modes),
                "subarchy/version": b"1\n"}
        image.write_bytes((area or outside()) + tar(tree, times))
        manifest = {"edition": "net", "source_commit": "c" * 40, "modified_files": [],
                    "builder_packages": {"archiso": "92-1"},
                    "repository_databases": {"core.db": "1" * 64, "subarchy.db": hashlib.sha256(package).hexdigest()},
                    "live_packages": {"base-3-2-any.pkg.tar.zst": "2" * 64, CORE: hashlib.sha256(package).hexdigest()},
                    **inputs}
        image.with_suffix(".manifest.json").write_text(json.dumps(manifest))
        return image

    def compare(self, *options):
        return subprocess.run([sys.executable, ROOT / "tools/iso/compare.py", *options, *self.images], text=True,
                              capture_output=True, env=dict(os.environ, TMPDIR=str(self.work),
                                                            PATH=f"{self.work}/bin:{os.environ['PATH']}"))

    def assert_first(self, layer, *lines):
        result = self.compare()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"first differing layer: {layer}\n", result.stdout)
        for line in lines:
            self.assertIn(line, result.stdout)
        return result.stdout

    def test_identical_builds(self):
        result = self.compare()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("the images are identical", result.stdout)
        self.assertNotIn("differs", result.stdout)

    def test_a_changed_input_is_refused_by_name(self):
        for inputs, named in (
                ({"builder_packages": {"archiso": "93-1"}}, "builder_packages: archiso: 92-1 / 93-1"),
                ({"source_commit": "d" * 40}, f"source_commit: {'c' * 40} / {'d' * 40}"),
                ({"live_packages": {CORE: "3" * 64}}, f"base-3-2-any.pkg.tar.zst: {'2' * 64} / absent")):
            with self.subTest(named=named):
                self.build("two", **inputs)
                result = self.compare()
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(named, result.stderr)
                self.assertNotIn("first differing layer", result.stdout)

    def test_an_image_without_its_manifest_is_refused(self):
        self.images[1].with_suffix(".manifest.json").unlink()
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no manifest", result.stderr)

    def test_package_contents_come_first(self):
        self.build("two", package=tar({".BUILDINFO": b"builddir = /c\n", "usr/bin/subcult": b"elf"}),
                   root={"etc/hosts": b"other"})
        output = self.assert_first("package contents", f"{CORE}: .BUILDINFO: contents", "differs live root files")
        self.assertNotIn("usr/bin/subcult", output)

    def test_a_package_packed_differently(self):
        files = {".BUILDINFO": b"builddir = /b\n", "usr/bin/subcult": b"elf"}
        self.build("two", package=tar(files) + bytes(512))
        self.assert_first("package files", "same    package contents")

    def test_a_package_file_that_was_not_kept(self):
        self.build("two", package=tar({".BUILDINFO": b"other"}))
        (self.work / "two/repo" / CORE).unlink()
        self.assert_first("package files", "unread  package contents")

    def test_live_root_files(self):
        self.build("two", root={"etc/hosts": b"hosts", "etc/empty": b"", "etc/with\\ space": b"TEXT"},
                   modes={"etc/empty": 600})
        output = self.assert_first("live root files", "etc/with\\ space: contents", "etc/empty: mode",
                                   "differs squashfs", "differs whole image")
        self.assertNotIn("etc/hosts", output)

    def test_squashfs_with_the_same_files(self):
        self.build("two", root={"etc/with\\ space": b"text", "etc/empty": b"", "etc/hosts": b"hosts"})
        self.assert_first("squashfs")

    def test_boot_files(self):
        self.build("two", boot=b"other")
        self.assert_first("boot files", "subarchy/boot/x86_64/initramfs-linux-zen.img")
        self.build("two", area=outside(esp=b"other"))
        self.assert_first("boot files", "EFI system partition")

    def test_iso_metadata(self):
        self.build("two", times={"subarchy/version": 1})
        self.assert_first("ISO metadata", "subarchy/version: time")
        self.build("two", area=outside(label=b"OTHER"))
        self.assert_first("ISO metadata", "volume descriptors")

    def test_only_the_image_differs(self):
        with self.images[1].open("ab") as file:
            file.write(b"\0")
        self.assert_first("whole image", "same    ISO metadata")

    def test_a_tool_that_fails_is_not_a_result(self):
        self.build("two", boot=b"other")
        (self.work / "bin/bsdtar").write_text("#!/usr/bin/env bash\nexit 1\n")
        result = self.compare()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
