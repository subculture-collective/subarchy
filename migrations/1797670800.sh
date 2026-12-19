#!/usr/bin/env bash
# The Dell XPS 13 DX13260's speaker amplifiers need linux-firmware-cirrus,
# which hardware detection did not select for them (#388). New installs get it
# from `subcult hw packages`; this installs it on an install from before.
# `subcult update` has synced the package databases by the time this runs.
# Plain sudo, like the other migrations; if sudo or pacman fails the
# migration stays pending.
subcult-hw match DX13260 || exit 0
packages=$(subcult-hw packages)
[[ $'\n'$packages$'\n' == *$'\nlinux-firmware-cirrus\n'* ]] || exit 0
pacman -T linux-firmware-cirrus >/dev/null && exit 0
echo "Installing linux-firmware-cirrus for this laptop's speakers"
sudo pacman -S --needed --noconfirm linux-firmware-cirrus ||
  { echo "linux-firmware-cirrus was not installed: run subcult update migrate again" >&2; exit 1; }
