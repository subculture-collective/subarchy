#!/usr/bin/env bash
# The default keymap (default/hypr/bindings.lua): no key is bound twice, the
# manual's list of keys is current, and every key has a name to show.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "keymap-test: $*" >&2; exit 1; }
lua=$(command -v lua5.4 || command -v lua || true)
[[ -n $lua ]] || { echo "keymap-test: lua not installed, skipped"; exit 0; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

keymap() { SUBCULT_PATH=$root "$lua" "$root/tools/hypr/keymap.lua" "$@"; }

keymap >"$work/keys.json" || fail "the default bindings do not load, or clash"
cmp -s "$work/keys.json" "$root/tools/site/keys.json" || fail "tools/site/keys.json is out of date: run make site-keys"

# The check itself: a clash is found whatever the order of the modifiers,
# the case, or the name of the key; the same key with another modifier is not one.
clash() { printf 'sub.bind("%s", "one", "a")\nsub.bind("%s", "two", "b")\n' "$1" "$2" >"$work/b.lua"; ! keymap "$work/b.lua" >/dev/null 2>&1; }
clash "SUPER + SHIFT + B" "SHIFT + SUPER + b" || fail "a repeated key was not found"
clash "SUPER + code:61" "SUPER + slash" || fail "a key repeated under its other name was not found"
clash "SUPER + code:10" "SUPER + 1" || fail "a number key repeated under its other name was not found"
if clash "SUPER + B" "SUPER + ALT + B"; then fail "different keys were called a clash"; fi

python3 - "$work/keys.json" "$root/default/hypr/key-names.json" <<'PY'
import json, sys
binds = json.load(open(sys.argv[1]))["bindings"]
names = json.load(open(sys.argv[2]))
missing = sorted({b["key"] for b in binds if len(b["key"]) > 1 and b["key"].lower() not in names})
if missing:
    sys.exit(f"keymap-test: default/hypr/key-names.json does not name {missing}")
if any(not b["section"] for b in binds):
    sys.exit("keymap-test: a binding comes before the first sub.section")
PY
echo "keymap-test: ok"
