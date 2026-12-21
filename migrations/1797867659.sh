#!/usr/bin/env bash
# Printing (ADR 0022, #294): CUPS, started on demand by cups.socket. New
# installs get it from install/packages and the installer; this sets it up on
# an install from before. A CUPS that is already there keeps its state, on,
# off or masked. `subcult update` has synced the package databases by the
# time this runs. Plain sudo, like the other migrations; if sudo or pacman
# fails the migration stays pending.
missing=$(pacman -T cups cups-filters cups-pk-helper) && exit 0
missing=${missing//$'\n'/ }
echo "Installing $missing for printing"
# shellcheck disable=SC2086 # one package per word
sudo pacman -S --needed --noconfirm $missing ||
  { echo "$missing not installed: run subcult update migrate again" >&2; exit 1; }
[[ " $missing " == *" cups "* ]] || exit 0
sudo systemctl enable --now cups.socket ||
  echo "To turn printing on: sudo systemctl enable --now cups.socket" >&2
