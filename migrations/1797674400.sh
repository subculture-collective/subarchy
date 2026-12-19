#!/usr/bin/env bash
# `subcult hw apply` no longer sets hid_apple's fnmode when another modprobe
# file does (#389). modprobe reads the files in name order and the last value
# wins, so Subarchy's hid_apple.conf (function keys first) overrides a choice
# made in, say, apple.conf. On an install with both, offer to set Subarchy's
# file aside, if it is unchanged, and rebuild the boot images: the keyboard
# driver loads from them with the options they carry.
# SUBCULT_TEST_ROOT: a stand-in filesystem root for tools/test/migration-fnmode-test.sh.
root=${SUBCULT_TEST_ROOT:-}
conf=$root/etc/modprobe.d/hid_apple.conf
# The SHA-256 of the file as Subarchy wrote it.
[[ -f $conf && $(sha256sum <"$conf") == "331e03e9bff3300ff7bce776a1774b354b749a53d46761c9792c12b50977dd82  -" ]] || exit 0
# The first other file that sets fnmode. A file hides one of the same name in
# a later directory; a backslash continues a line.
other=
seen=" hid_apple.conf "
for f in "$root"/{etc,run,usr/local/lib,usr/lib}/modprobe.d/*.conf; do
  [[ -f $f && $seen != *" ${f##*/} "* ]] || continue
  seen+="${f##*/} "
  if sed -e ':a' -e '/\\$/{N;s/\\\n//;ba' -e '}' "$f" |
    grep -E '^[[:space:]]*options[[:space:]]+hid[-_]apple[[:space:]](.*[[:space:]])?fnmode=' >/dev/null; then
    other=$f
    break
  fi
done
[[ -n $other ]] || exit 0
echo "$other sets the function keys of Apple-style keyboards (hid_apple fnmode), and so does Subarchy's $conf."
printf "Set Subarchy's file aside, so that only yours counts, and rebuild the boot images? [y/N] "
read -r answer || answer=
[[ $answer == [yY]* ]] || { echo "Kept both."; exit 0; }
# modprobe reads only names that end in .conf.
saved=$conf.subarchy-saved
before=$(mktemp)
trap 'rm -f -- "$before"' EXIT
sudo mv "$conf" "$saved"
# limine-mkinitcpio exits 0 when mkinitcpio fails for one kernel, so check
# that every boot image is new.
rebuilt() {
  sudo limine-mkinitcpio || return 1
  local fresh stale
  fresh=$(sudo find "$root/boot/EFI/Linux" -maxdepth 1 -name 'subarchy_*.efi' -newer "$before")
  stale=$(sudo find "$root/boot/EFI/Linux" -maxdepth 1 -name 'subarchy_*.efi' ! -newer "$before")
  [[ -n $fresh && -z $stale ]] || { echo "Not rebuilt: ${stale:-no boot images found}" >&2; return 1; }
}
if ! rebuilt; then
  sudo mv "$saved" "$conf"
  echo "The boot images could not all be rebuilt; $conf is back, and the next update asks again." >&2
  exit 1
fi
echo "The change applies from the next boot."
echo "To undo: sudo mv $saved $conf && sudo limine-mkinitcpio"
