#!/usr/bin/env bash
# `subcult hw apply` no longer blacklists clevo_xsm_wmi on TUXEDO and
# Slimbook machines (#386). Arch's kernels have no such module: the file only
# stops a clevo-xsm-wmi the owner installed, and it was meant to make way for
# the TUXEDO drivers, which Subarchy does not install. Offer to set aside the
# file an earlier install wrote. An edited file, and a machine with the
# TUXEDO drivers, are left alone. The boot images keep their copy until their
# next build: the system reads /etc again once it has started, so they need
# no rebuild now.
# SUBCULT_TEST_ROOT: a stand-in filesystem root for tools/test/migration-clevo-wmi-test.sh.
root=${SUBCULT_TEST_ROOT:-}
conf=$root/etc/modprobe.d/blacklist-clevo-xsm-wmi.conf
cmp -s "$conf" - <<'EOF' || exit 0
# Subarchy hardware fix tuxedo-keyboard (ADR 0050)
blacklist clevo_xsm_wmi
EOF
! compgen -G "$root/usr/src/tuxedo-*" >/dev/null || exit 0
[[ -z $(find "$root/usr/lib/modules" \( -name 'clevo_wmi.ko*' -o -name 'tuxedo_keyboard.ko*' \) -print -quit) ]] || exit 0
echo "$conf stops only the clevo-xsm-wmi driver, and the TUXEDO drivers it made way for are not installed."
printf 'Set it aside? [y/N] '
read -r answer || answer=
[[ $answer == [yY]* ]] || { echo "Kept."; exit 0; }
# modprobe reads only names that end in .conf.
sudo mv "$conf" "$conf.subarchy-saved"
echo "To undo: sudo mv $conf.subarchy-saved $conf"
