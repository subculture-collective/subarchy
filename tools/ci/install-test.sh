#!/usr/bin/env bash
# Run as root in the job container after tools/ci/build-iso.sh. Installs
# from the image that script built into a QEMU disk, then boots the disk and
# runs every check of tools/iso/install-test.py (issue #68).
#
# full: the guided, offline install: the image's own setup command,
# installer and repository, with the guest's network off. That is what a
# person installs from, and the result does not depend on a mirror answering.
# net: the guided install from the network-install image (#329), online.
#
# full-online: the same guided install from the full image with the guest's
# network on (#337). It must take Arch's packages from the archive at the
# snapshot date, not the image's repository, and the installed system must
# show no "local is newer" warnings for Arch's packages against the stable
# channel. Subarchy's own are this commit's, ahead of stable until promoted.
#
# Usage: install-test.sh [full|full-online|net]   (default full)
set -euo pipefail

edition=${1:-full}
case $edition in
  full) mode=--offline; image=full ;;
  full-online) mode=; image=full ;;
  net) mode=--net; image=net ;;
  *) echo "install-test: unknown edition $edition (full, full-online or net)" >&2; exit 1 ;;
esac
root=$(git rev-parse --show-toplevel)
pacman -S --noconfirm --needed qemu-img swtpm imagemagick
isos=("$root"/build/iso/subarchy-"$image"-*.iso)
cd "$root"
python3 tools/iso/install-test.py --guided ${mode:+"$mode"} "${isos[0]}"
