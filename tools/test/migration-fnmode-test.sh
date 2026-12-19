#!/usr/bin/env bash
# The migration that offers to set aside Subarchy's hid_apple.conf (#389),
# against a fake root with stand-ins for sudo and limine-mkinitcpio: only an
# unchanged file, only when another file sets fnmode, and only after a yes; a
# failed rebuild puts the file back.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
migration=$root/migrations/1797674400.sh
fail() { echo "migration-fnmode-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/bin"
export MIG_TEST="$work" SUBCULT_TEST_ROOT="$work/root" PATH="$work/bin:$PATH"
printf '#!/bin/bash\nexec "$@"\n' >"$work/bin/sudo"
cat >"$work/bin/limine-mkinitcpio" <<'STUB'
#!/bin/bash
echo rebuild >>"$MIG_TEST/rebuilds"
[[ ! -e $MIG_TEST/rebuild-fails ]] || exit 1
later=@$(($(date +%s) + 60))
touch -d "$later" "$SUBCULT_TEST_ROOT/boot/EFI/Linux/subarchy_linux-zen.efi"
[[ -e $MIG_TEST/lts-fails ]] || touch -d "$later" "$SUBCULT_TEST_ROOT/boot/EFI/Linux/subarchy_linux-lts.efi"
STUB
chmod +x "$work"/bin/*

dir=$work/root/etc/modprobe.d
conf=$dir/hid_apple.conf
saved=$conf.subarchy-saved
fresh() { # $1: the other file under the root, $2: its text
  rm -rf "$work/root" "$work"/{rebuild-fails,lts-fails}
  : >"$work/rebuilds"
  mkdir -p "$dir" "$work/root/boot/EFI/Linux" "$work/root/usr/lib/modprobe.d"
  touch -d 2026-01-01 "$work/root/boot/EFI/Linux/subarchy_linux-"{zen,lts}.efi
  printf '# Subarchy hardware fix hid-apple-fkeys (ADR 0050)\noptions hid_apple fnmode=2\n' >"$conf"
  cp "$conf" "$work/original"
  printf '%b' "$2" >"$work/root/$1"
}
run() { bash -euo pipefail "$migration" <<<"$1" >"$work/out" 2>&1; }
untouched() { [[ -e $conf && ! -e $saved && ! -s $work/rebuilds ]] || fail "$1: something changed"; }

media='options hid_apple fnmode=1\n'
for text in "$media" '  options\thid-apple iso_layout=0 fnmode=1\n' 'options hid_apple \\\n fnmode=1\n'; do
  fresh etc/modprobe.d/apple.conf "$text"
  run y || fail "failed on ${text@Q}: $(<"$work/out")"
  [[ ! -e $conf && $(wc -l <"$work/rebuilds") == 1 ]] || fail "not set aside for ${text@Q}"
  cmp -s "$saved" "$work/original" || fail "the saved copy differs"
done
run y || fail "the second run failed"
[[ ! -s $work/out && $(wc -l <"$work/rebuilds") == 1 ]] || fail "the second run did something"

fresh usr/lib/modprobe.d/apple.conf "$media"
run y || fail "failed on a package's file"
[[ ! -e $conf ]] || fail "a package's file was not seen"
undo=$(sed -n 's/.*To undo: //p' "$work/out")
[[ -n $undo ]] || fail "no undo command"
bash -c "$undo"
cmp -s "$conf" "$work/original" || fail "undo did not restore the file"

# Nothing to ask about.
for text in '# options hid_apple fnmode=1\n' 'options hid_apple swap_opt_cmd=1\n' 'options hid_appletb_kbd fnmode=1\n'; do
  fresh etc/modprobe.d/apple.conf "$text"
  run y || fail "failed on ${text@Q}"
  untouched "${text@Q}"
  [[ ! -s $work/out ]] || fail "asked about ${text@Q}"
done
fresh usr/lib/modprobe.d/apple.conf "$media"
: >"$dir/apple.conf"
run y || fail "failed on a masked file"
untouched "masked file"
fresh etc/modprobe.d/apple.conf "$media"
echo '# mine' >>"$conf"
run y || fail "failed on an edited file"
untouched "edited file"

for answer in n ""; do
  fresh etc/modprobe.d/apple.conf "$media"
  run "$answer" || fail "declining failed"
  untouched "answer '$answer'"
done

for broken in rebuild-fails lts-fails; do
  fresh etc/modprobe.d/apple.conf "$media"
  : >"$work/$broken"
  run y && fail "$broken: the migration passed"
  cmp -s "$conf" "$work/original" || fail "$broken: the file was not put back"
  [[ ! -e $saved ]] || fail "$broken: the saved copy was left"
done
echo "migration-fnmode-test: ok"
