#!/usr/bin/env bash
# The printing migration (#294), with stand-ins for sudo, pacman and
# systemctl: it installs what is missing, turns the socket on only when it
# installed CUPS itself, and stays pending when pacman fails.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
migration=$root/migrations/1797867659.sh
fail() { echo "migration-printing-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
export MIG_TEST="$work"
bash=$(command -v bash)

cat >"$work/bin/sudo" <<'STUB'
#!/bin/bash
exec "$@"
STUB
cat >"$work/bin/systemctl" <<'STUB'
#!/bin/bash
echo "systemctl $*" >>"$MIG_TEST/calls"
[[ ! -e $MIG_TEST/systemctl-fails ]]
STUB
# pacman -T prints the packages not in $MIG_TEST/installed and exits 127 if any.
cat >"$work/bin/pacman" <<'STUB'
#!/bin/bash
if [[ $1 == -T ]]; then
  shift
  rc=0
  have=$(<"$MIG_TEST/installed")
  for p; do [[ " $have " == *" $p "* ]] || { echo "$p"; rc=127; }; done
  exit $rc
fi
echo "pacman $*" >>"$MIG_TEST/calls"
[[ ! -e $MIG_TEST/pacman-fails ]]
STUB
chmod +x "$work"/bin/*

fresh() { rm -f "$work"/{pacman-fails,systemctl-fails,calls}; echo "$1" >"$work/installed"; }
run() { PATH="$work/bin" "$bash" -euo pipefail "$migration" >/dev/null 2>&1; }
calls() { cat "$work/calls" 2>/dev/null || true; }
enable='systemctl enable --now cups.socket'

fresh ""
run || fail "the migration failed"
[[ $(calls) == "pacman -S --needed --noconfirm cups cups-filters cups-pk-helper"$'\n'"$enable" ]] || fail "nothing installed: $(calls)"

# CUPS was there: its units stay as the user has them.
fresh "cups cups-filters"
run || fail "the migration failed with CUPS installed"
[[ $(calls) == "pacman -S --needed --noconfirm cups-pk-helper" ]] || fail "CUPS installed: $(calls)"

fresh "cups cups-filters cups-pk-helper"
run || fail "the migration failed with everything installed"
[[ -z $(calls) ]] || fail "all installed: $(calls)"

# A failed pacman leaves the migration pending and the socket alone.
fresh ""
touch "$work/pacman-fails"
if run; then fail "a failed pacman did not leave the migration pending"; fi
[[ $(calls) != *systemctl* ]] || fail "socket enabled without CUPS: $(calls)"

# The packages are in, so a socket that cannot start does not retry them.
fresh ""
touch "$work/systemctl-fails"
run || fail "a failed socket left the migration pending"

# A new install gets them from an install list, and the installer's socket.
for p in cups cups-filters cups-pk-helper; do
  grep -qx "$p" "$root"/install/packages/*.txt || fail "no install list names $p"
done
grep -q ' cups\.socket ' "$root/install/subarchy-install" || fail "the installer does not enable cups.socket"
echo "migration-printing-test: ok"
