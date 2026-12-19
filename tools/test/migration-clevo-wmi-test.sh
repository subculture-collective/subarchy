#!/usr/bin/env bash
# The migration that offers to set aside the Clevo WMI blacklist (#386),
# against a fake root with a stand-in for sudo: only an unchanged Subarchy
# file, only without the TUXEDO drivers, and only after a yes.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
migration=$root/migrations/1797667200.sh
fail() { echo "migration-clevo-wmi-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
printf '#!/bin/bash\nexec "$@"\n' >"$work/bin/sudo"
chmod +x "$work/bin/sudo"
export PATH="$work/bin:$PATH"

conf=$work/root/etc/modprobe.d/blacklist-clevo-xsm-wmi.conf
saved=$conf.subarchy-saved
fresh() {
  rm -rf "$work/root"
  mkdir -p "${conf%/*}" "$work/root/usr/lib/modules/7.3.4-zen/kernel"
  printf '# Subarchy hardware fix tuxedo-keyboard (ADR 0050)\nblacklist clevo_xsm_wmi\n' >"$conf"
}
run() { SUBCULT_TEST_ROOT="$work/root" bash -euo pipefail "$migration" <<<"$1" >"$work/out" 2>&1 || fail "exit $?: $(<"$work/out")"; }
untouched() { [[ -e $conf && ! -e $saved ]] || fail "$1: the file was moved"; }

fresh
cp "$conf" "$work/original"
run y
[[ ! -e $conf ]] || fail "the blacklist is still active"
cmp -s "$saved" "$work/original" || fail "the saved copy differs"
run y
[[ ! -s $work/out ]] || fail "the second run said: $(<"$work/out")"

# The printed command puts the same bytes back.
cmd=$(sed -n 's/.*To undo: sudo //p' <<<"$(fresh; SUBCULT_TEST_ROOT="$work/root" bash -euo pipefail "$migration" <<<y)")
[[ -n $cmd ]] || fail "no undo command printed"
bash -c "$cmd"
cmp -s "$conf" "$work/original" || fail "undo did not restore the file"

fresh; run n; untouched "declined"
fresh; run ""; untouched "no answer"
fresh; echo "# mine" >>"$conf"; run y; untouched "edited file"
[[ ! -s $work/out ]] || fail "asked about an edited file"
for driver in usr/src/tuxedo-drivers-4.25.2/dkms.conf usr/src/tuxedo-keyboard-3.2.14/dkms.conf \
  usr/lib/modules/7.3.4-zen/updates/dkms/clevo_wmi.ko.zst; do
  fresh; install -D /dev/null "$work/root/$driver"; run y; untouched "$driver"
  [[ ! -s $work/out ]] || fail "asked although $driver exists"
done
fresh; rm "$conf"; run y
[[ ! -s $work/out && ! -e $saved ]] || fail "no file: something happened"

echo "migration-clevo-wmi-test: ok"
