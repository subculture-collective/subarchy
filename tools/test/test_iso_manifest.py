#!/usr/bin/env python3
"""Run tools/iso/build.sh with stand-ins for pacman, makepkg and mkarchiso, and
check the input manifest beside each image (#376). No root, network or Arch."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
EPOCH = 1700000000

# $W is the test's directory. The sudo stand-in drops the environment, as
# sudo does, so nothing reaches mkarchiso unless build.sh passes it.
STUBS = {
    "sudo": 'exec env -i PATH="$PATH" "$@"',
    "go": "true",
    "makepkg": '''echo "$SOURCE_DATE_EPOCH" >"$W/epoch-makepkg"
echo "$BUILDDIR" >>"$W/builddirs"
printf core >"$PKGDEST/subarchy-0.0.0-1-x86_64.pkg.tar.zst"''',
    # Like the real one, it dates the entries by the clock; here by chance, so
    # that two quick builds differ.
    "repo-add": '''shift
tree=$(mktemp -d -p "$W")
mkdir "$tree/subarchy-0.0.0-1"
echo database >"$tree/subarchy-0.0.0-1/desc"
touch -d "@$((1500000000 + RANDOM))" "$tree/subarchy-0.0.0-1/desc"
for kind in db files; do
  tar -C "$tree" -czf "${1%.db.tar.gz}.$kind.tar.gz" subarchy-0.0.0-1
  ln -sf "subarchy.$kind.tar.gz" "${1%.db.tar.gz}.$kind"
done''',
    "pacman-conf": 'echo "$W/cache"',
    "pacman": '''case " $* " in
  *" -T "*) ;;
  *" -Q "*) cat "$W/builder" ;;
  *" -Si "*) echo "Version : 7.0-1" ;;
  *" -Syyw "*) printf zen >"$W/src/build/repo/linux-zen-7.0-1-x86_64.pkg.tar.zst" ;;
  *" -Syy "*)
    db=$(printf '%s\\n' "$@" | grep -A1 -x -- --dbpath | tail -1)
    mkdir -p "$db/sync"
    printf 'core database' >"$db/sync/core.db"
    printf 'extra database' >"$db/sync/extra.db" ;;
esac''',
    "mkarchiso": '''while (($#)); do [[ $1 == -o ]] && out=$2; [[ $1 == -w ]] && shift; shift; done
echo "$SOURCE_DATE_EPOCH" >>"$W/epoch-mkarchiso"
name=$(sed -n 's/^iso_name="\\(subarchy-.*\\)"$/\\1/p' "$W/src/build/iso-profile/profiledef.sh")
printf iso >"$out/$name-x86_64.iso"''',
    "bsdtar": 'cat "$W/pkglist"',
}

# The live root's packages, as pacman cached them: one per architecture kind.
CACHED = {"linux-zen-7.0-1-x86_64.pkg.tar.zst": b"zen", "base-3-2-any.pkg.tar.zst": b"base",
          "subarchy-0.0.0-1-x86_64.pkg.tar.zst": b"core"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Manifest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="iso manifest ")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name).resolve()
        self.src = self.work / "src"
        self.out = self.work / "out"
        for directory in ("tools/iso", "iso/profile", "default/pacman", "install/packages", "packaging/subarchy"):
            (self.src / directory).mkdir(parents=True)
        for script in ("build.sh", "manifest.py"):
            shutil.copy2(ROOT / "tools/iso" / script, self.src / "tools/iso")
        (self.src / "iso/profile/pacman.conf").write_text("Server = file://@LOCAL_REPO@\n")
        (self.src / "iso/profile/profiledef.sh").write_text("")
        (self.src / "default/pacman/snapshot").write_text("2026/11/15\n")
        (self.src / "install/subarchy-install").write_text("")
        (self.src / "install/packages/base.txt").write_text("base\n")
        (self.src / "packaging/subarchy/PKGBUILD").write_text("pkgname=subarchy\n")
        (self.src / ".gitignore").write_text("/build/\n")

        self.env = dict(os.environ, W=str(self.work), PATH=f"{self.work}/bin:{os.environ['PATH']}",
                        SUBARCHY_ISO_WORK=str(self.work / "mkarchiso"), SOURCE_DATE_EPOCH="1",
                        GIT_AUTHOR_DATE=f"{EPOCH} +0000", GIT_COMMITTER_DATE=f"{EPOCH} +0000",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for command in (["init", "-q"], ["add", "-A"],
                        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "t"]):
            subprocess.run(["git", "-C", self.src, *command], env=self.env, check=True)

        (self.work / "bin").mkdir()
        for name, body in STUBS.items():
            path = self.work / "bin" / name
            # W is written into each stub: the sudo stand-in clears it.
            path.write_text(f"#!/usr/bin/env bash\nW='{self.work}'\n{body}\n")
            path.chmod(0o755)
        (self.work / "cache").mkdir()
        for name, data in CACHED.items():
            (self.work / "cache" / name).write_bytes(data)
        (self.work / "builder").write_text("archiso 92-1\nsquashfs-tools 4.7-1\n")
        (self.work / "pkglist").write_text("linux-zen 7.0-1\nbase 3-2\nsubarchy 0.0.0-1\n")

    def build(self, editions="full net"):
        return subprocess.run(["bash", "tools/iso/build.sh", str(self.out)], cwd=self.src, text=True,
                              capture_output=True, env=dict(self.env, SUBARCHY_ISO_EDITIONS=editions))

    def manifest(self, edition):
        return json.loads((self.out / f"subarchy-{edition}-x86_64.manifest.json").read_text())

    def test_each_image_gets_a_manifest_of_its_inputs(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        head = subprocess.run(["git", "-C", self.src, "rev-parse", "HEAD"], text=True,
                              capture_output=True, check=True).stdout.strip()
        common = {
            "source_commit": head,
            "modified_files": [],
            "source_date_epoch": EPOCH,
            "arch_snapshot": "2026/11/15",
            "builder_packages": {"archiso": "92-1", "squashfs-tools": "4.7-1"},
            "repository_databases": {"core.db": digest(b"core database"), "extra.db": digest(b"extra database"),
                                     "subarchy.db": digest((self.src / "build/repo/subarchy.db").read_bytes())},
            "live_packages": {name: digest(data) for name, data in CACHED.items()},
        }
        carried = {"linux-zen-7.0-1-x86_64.pkg.tar.zst": digest(b"zen"),
                   "subarchy-0.0.0-1-x86_64.pkg.tar.zst": digest(b"core")}
        self.assertEqual(self.manifest("full"), dict(common, edition="full", repository_packages=carried))
        self.assertEqual(self.manifest("net"), dict(common, edition="net"))

    def test_the_commit_epoch_crosses_sudo_and_overrides_the_callers(self):
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.work / "epoch-makepkg").read_text(), f"{EPOCH}\n")
        self.assertEqual((self.work / "epoch-mkarchiso").read_text(), f"{EPOCH}\n" * 2)

    def test_two_builds_share_the_build_path_and_the_repository_databases(self):
        databases = []
        for _ in range(2):
            result = self.build("net")
            self.assertEqual(result.returncode, 0, result.stderr)
            databases.append([(self.src / "build/repo" / name).read_bytes()
                              for name in ("subarchy.db", "subarchy.files")])
        self.assertEqual(*databases)
        # makepkg records its build directory in the package's .BUILDINFO.
        self.assertEqual((self.work / "builddirs").read_text(), f"{self.work}/mkarchiso-makepkg\n" * 2)
        self.assertFalse((self.work / "mkarchiso-makepkg").exists())

    def test_local_changes_are_named(self):
        (self.src / "packaging/subarchy/PKGBUILD").write_text("pkgname=subarchy\npkgrel=9\n")
        (self.src / "iso/profile/extra").write_text("x")
        result = self.build("net")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.manifest("net")["modified_files"],
                         ["iso/profile/extra", "packaging/subarchy/PKGBUILD"])

    def assert_no_manifest(self, message):
        # A manifest left by an earlier build must not pass for this one's.
        self.out.mkdir(exist_ok=True)
        stale = self.out / "subarchy-net-x86_64.manifest.json"
        stale.write_text("{}")
        result = self.build("net")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)
        self.assertFalse(stale.exists())

    def test_an_empty_package_list_fails_the_build(self):
        (self.work / "pkglist").write_text("")
        self.assert_no_manifest("live_packages")

    def test_a_package_without_its_file_fails_the_build(self):
        (self.work / "cache/base-3-2-any.pkg.tar.zst").unlink()
        self.assert_no_manifest("no file for base 3-2")

    def test_an_empty_package_file_fails_the_build(self):
        (self.work / "cache/base-3-2-any.pkg.tar.zst").write_bytes(b"")
        self.assert_no_manifest("base-3-2-any.pkg.tar.zst")

    def test_unknown_builder_versions_fail_the_build(self):
        for listing, message in (("", "builder_packages"), ("pacman 7.0-1\n", "archiso")):
            with self.subTest(listing=listing):
                (self.work / "builder").write_text(listing)
                self.assert_no_manifest(message)

    def test_a_missing_database_fails_the_build(self):
        pacman = self.work / "bin/pacman"
        pacman.write_text(pacman.read_text().replace("""printf 'extra database' >"$db/sync/extra.db" ;;""", ";;"))
        self.assert_no_manifest("extra.db")

    def test_the_files_on_the_iso_are_dated_by_the_commit(self):
        staged = self.work / "iso files"
        (staged / "EFI").mkdir(parents=True)
        (staged / "EFI/BOOTx64.EFI").write_text("efi")
        xorriso = self.work / "bin/xorriso"
        xorriso.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$@\"\n")
        xorriso.chmod(0o755)
        result = subprocess.run(
            ["bash", "-euc", 'declare -A file_permissions; . "$1"; xorriso -as mkisofs "$2/"', "_", ROOT / "iso/profile/profiledef.sh", staged],
            env=dict(self.env, SOURCE_DATE_EPOCH=str(EPOCH)), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["-as", "mkisofs", f"{staged}/"])
        self.assertEqual({path.stat().st_mtime for path in (staged, *staged.rglob("*"))}, {EPOCH})


if __name__ == "__main__":
    unittest.main()
