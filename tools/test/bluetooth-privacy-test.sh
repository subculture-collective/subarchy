#!/usr/bin/env bash
# `subcult setup bluetooth privacy` against a fake root with stand-ins for
# sudo and busctl (#390): on writes one marked setting, only for a Low Energy
# adapter with no known devices and no Privacy setting of the user's; off
# takes back exactly what on wrote.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cmd=$root/bin/subcult-setup-bluetooth-privacy
fail() { echo "bluetooth-privacy-test: $*" >&2; exit 1; }
[[ $EUID -ne 0 ]] || { echo "bluetooth-privacy-test: the command refuses root, skipped"; exit 0; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
export BT_TEST="$work" SUBCULT_TEST_ROOT="$work/root" PATH="$work/bin:$PATH"
cat >"$work/bin/sudo" <<'STUB'
#!/bin/bash
[[ ! -e $BT_TEST/no-sudo ]] || exit 1
exec "$@"
STUB
cat >"$work/bin/busctl" <<'STUB'
#!/bin/bash
[[ -s $BT_TEST/objects ]] && cat "$BT_TEST/objects"
STUB
chmod +x "$work"/bin/*

conf=$work/root/etc/bluetooth/main.conf
shipped='[General]\n\n# Defaults to "off"\n#Privacy = off\n\n[Policy]\n#AutoEnable=true\n'
adapter() { # $1: the adapter's roles, as JSON
  printf '{"type":"a{oa{sa{sv}}}","data":[{"/org/bluez":{"org.bluez.AgentManager1":{}},"/org/bluez/hci0":{"org.bluez.Adapter1":{"Roles":{"type":"as","data":%s}}}}]}' "$1" >"$work/objects"
}
fresh() { # $1: main.conf's text
  rm -rf "$work/root" "$work/no-sudo"
  mkdir -p "${conf%/*}" "$work/root/var/lib/bluetooth/00:11:22:33:44:55/cache"
  printf '%b' "$1" >"$conf"
  cp "$conf" "$work/original"
  adapter '["central","peripheral"]'
}
run() { bash "$cmd" "$@" >"$work/out" 2>&1; }
untouched() { cmp -s "$conf" "$work/original" || fail "$1: main.conf changed"; }
refused() { # $1: what for, $2: the text expected in the message
  if run on; then fail "$1: not refused"; fi
  grep -q -- "$2" "$work/out" || fail "$1: says $(<"$work/out")"
  untouched "$1"
}

# On, on again, off, off again.
fresh "$shipped"
chmod 640 "$conf"
run on || fail "on failed: $(<"$work/out")"
[[ $(sed -n 1p "$conf") == '[General]' && $(sed -n 3p "$conf") == 'Privacy = device' ]] || fail "not set in [General]: $(<"$conf")"
[[ $(stat -c %a "$conf") == 640 ]] || fail "the file's mode changed"
grep -q 'restart bluetooth' "$work/out" || fail "does not say when it applies"
cp "$conf" "$work/on"
run on || fail "the second on failed"
cmp -s "$conf" "$work/on" || fail "the second on changed the file"
run off || fail "off failed: $(<"$work/out")"
untouched "off"
run off || fail "the second off failed"
untouched "the second off"

# Off keeps edits made since, and works with devices paired and no adapter.
fresh "$shipped"
run on
echo '#mine' | tee -a "$conf" >>"$work/original"
mkdir -p "$work/root/var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB"
: >"$work/root/var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB/info"
: >"$work/objects"
run off || fail "off with a paired device failed: $(<"$work/out")"
untouched "off after an edit"
[[ -e $work/root/var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB/info ]] || fail "off removed a bond"

# A setting of the user's stays, whatever it is, for on and for off.
for value in off device network limited-device ''; do
  fresh "[General]\n  Privacy=$value\n"
  refused "Privacy=$value" 'already sets Privacy'
  run off || fail "off failed on Privacy=$value"
  untouched "off on Privacy=$value"
done
fresh "[General]\nName = x\n[Policy]\nAutoEnable=true\n[General]\nPrivacy = off\n"
refused "a second [General]" 'already sets Privacy'
# The value on wrote, changed by the user, is the user's.
fresh "$shipped"
run on
sed -i 's/^Privacy = device$/Privacy = off/' "$conf"
cp "$conf" "$work/original"
refused "a changed value" 'already sets Privacy'
run off || fail "off failed on a changed value"
untouched "off on a changed value"

# The same key elsewhere is not this setting.
fresh "[Policy]\nPrivacy = off\n[General]\nPrivacyX = 1\n"
run on || fail "a key of another group counted: $(<"$work/out")"
[[ $(sed -n 5p "$conf") == 'Privacy = device' ]] || fail "not set in the real [General]: $(<"$conf")"

# Known devices, an adapter without Low Energy, no adapter, no service.
fresh "$shipped"
mkdir -p "$work/root/var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB"
: >"$work/root/var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB/info"
refused "a paired device" 'Forget'
fresh "$shipped"
adapter '[]'
refused "a BR/EDR adapter" 'Low Energy'
fresh "$shipped"
echo '{"type":"a{oa{sa{sv}}}","data":[{"/org/bluez":{"org.bluez.AgentManager1":{}}}]}' >"$work/objects"
refused "no adapter" 'Low Energy'
: >"$work/objects"
refused "no service" 'Low Energy'

# Nothing to write to, and a sudo that fails while looking for devices.
fresh ''
refused "an empty file" 'no \[General\]'
fresh "$shipped"
: >"$work/no-sudo"
refused "no sudo" 'could not'
rm -f "$work/no-sudo" "$conf"
if run on; then fail "no main.conf: not refused"; fi
[[ ! -e $conf ]] || fail "created main.conf"
run off || fail "off without main.conf failed"

if run; then fail "accepted no argument"; fi
if run bogus; then fail "accepted an unknown argument"; fi
echo "bluetooth-privacy-test: ok"
