#!/usr/bin/env bash
# The Dell DX13260 firmware migration (#388), with stand-ins for subcult-hw,
# sudo and pacman: it installs linux-firmware-cirrus on that laptop when the
# package is selected and missing, and stays pending when that fails.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
migration=$root/migrations/1797670800.sh
fail() { echo "migration-dell-dx13260-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
export MIG_TEST="$work"
bash=$(command -v bash)

cat >"$work/bin/subcult-hw" <<'STUB'
#!/bin/bash
case $1 in
  match) [[ $2 == DX13260 && -e $MIG_TEST/dx13260 ]] ;;
  packages) printf '%s\n' intel-ucode $(<"$MIG_TEST/selected") thermald ;;
esac
STUB
cat >"$work/bin/sudo" <<'STUB'
#!/bin/bash
echo "sudo $*" >>"$MIG_TEST/calls"
[[ ! -e $MIG_TEST/sudo-refuses ]] || exit 1
exec "$@"
STUB
cat >"$work/bin/pacman" <<'STUB'
#!/bin/bash
[[ $1 != -T ]] || { [[ -e $MIG_TEST/installed ]]; exit; }
: >"$MIG_TEST/installed"
STUB
chmod +x "$work"/bin/*

fresh() {
  rm -f "$work"/{installed,sudo-refuses}
  : >"$work/calls"
  touch "$work/dx13260"
  echo linux-firmware-cirrus >"$work/selected"
}
run() { PATH="$work/bin" "$bash" -euo pipefail "$migration" >/dev/null 2>&1; }

fresh
run || fail "the migration failed"
[[ $(<"$work/calls") == "sudo pacman -S --needed --noconfirm linux-firmware-cirrus" ]] || fail "calls: $(<"$work/calls")"
: >"$work/calls"
run || fail "the second run failed"
[[ ! -s $work/calls ]] || fail "installed again: $(<"$work/calls")"

fresh; rm "$work/dx13260"
run || fail "the migration failed on another machine"
[[ ! -s $work/calls ]] || fail "another machine got the firmware"
fresh; echo linux-firmware-intel >"$work/selected"
run || fail "the migration failed where the package is not selected"
[[ ! -s $work/calls ]] || fail "installed a package detection did not select"

fresh; touch "$work/sudo-refuses"
if run; then fail "a refused sudo did not leave the migration pending"; fi
echo "migration-dell-dx13260-test: ok"
