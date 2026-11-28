#!/usr/bin/env bash
# tools/release/prepare-release.sh with fake ISOs in a temp directory: the
# copies carry the release names and the original bytes, the originals stay,
# SHA256SUMS is what `sha256sum -c` reads, a hash that does not match the
# build's .sha256 is refused and leaves nothing behind, an existing release
# file is refused untouched, and the printed gpg command names the key's
# fingerprint when a public key file is given (gpg permitting).
set -euo pipefail

root=$(git rev-parse --show-toplevel)
script=$root/tools/release/prepare-release.sh
fail() { echo "prepare-release-test: $*" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"

mkdir build
printf 'full image bytes\n' >build/subarchy-full-20261128-x86_64.iso
printf 'net image bytes\n' >build/subarchy-net-20261128-x86_64.iso
for e in full net; do
  (cd build && sha256sum "subarchy-$e-20261128-x86_64.iso" >"subarchy-$e-20261128-x86_64.iso.sha256")
done
full=build/subarchy-full-20261128-x86_64.iso
net=build/subarchy-net-20261128-x86_64.iso

# Good run.
"$script" --out rel 0.0.0 "$full" "$net" >run.out
if [ ! -f "$full" ] || [ ! -f "$net" ]; then fail "an original was moved"; fi
cmp "$full" rel/subarchy-0.0.0-x86_64.iso || fail "full copy differs"
cmp "$net" rel/subarchy-0.0.0-net-x86_64.iso || fail "net copy differs"
(cd rel && sha256sum --check --strict SHA256SUMS >/dev/null) || fail "sha256sum -c rejects SHA256SUMS"
[ "$(wc -l <rel/SHA256SUMS)" -eq 2 ] || fail "SHA256SUMS should have two lines"
want=$(awk '{print $1}' "$full.sha256")
grep -qx "$want  subarchy-0.0.0-x86_64.iso" rel/SHA256SUMS || fail "SHA256SUMS line format (full)"
grep -Eqx '[0-9a-f]{64}  subarchy-0.0.0-net-x86_64.iso' rel/SHA256SUMS || fail "SHA256SUMS line format (net)"
grep -q -- '--armor --detach-sign --local-user <RELEASE-KEY-FINGERPRINT> --output SHA256SUMS.asc SHA256SUMS' run.out ||
  fail "gpg command not printed"

# Existing release file: refused, nothing changed.
before=$(sha256sum rel/SHA256SUMS)
if "$script" --out rel 0.0.0 "$full" "$net" 2>err.out; then fail "overwrite accepted"; fi
grep -q 'refusing to overwrite' err.out || fail "no overwrite message"
[ "$before" = "$(sha256sum rel/SHA256SUMS)" ] || fail "existing SHA256SUMS changed"

# One existing file in an otherwise empty directory: still refused, no copies made.
mkdir part
: >part/SHA256SUMS.asc
if "$script" --out part 0.0.0 "$full" "$net" 2>err.out; then fail "existing signature overwritten"; fi
[ ! -e part/subarchy-0.0.0-x86_64.iso ] || fail "copied despite an existing file"

# Mismatched hash on the net image: refused, no release files left.
printf 'corrupted\n' >build/subarchy-net-bad-x86_64.iso
cp "$full" build/subarchy-full-ok-x86_64.iso
cp "$full.sha256" build/subarchy-full-ok-x86_64.iso.sha256
cp "$net.sha256" build/subarchy-net-bad-x86_64.iso.sha256
if "$script" --out bad 0.0.0 build/subarchy-full-ok-x86_64.iso build/subarchy-net-bad-x86_64.iso 2>err.out; then fail "mismatch accepted"; fi
grep -q 'build recorded' err.out || fail "no mismatch message"
[ -z "$(ls bad 2>/dev/null)" ] || fail "files left after a mismatch: $(ls bad)"

# Swapped or repeated images: refused before anything is written.
if "$script" --out swap 0.0.0 "$net" "$full" 2>err.out; then fail "swapped images accepted"; fi
grep -q 'not a full image build' err.out || fail "no message for swapped images"
cp "$full" build/subarchy-net-copy-x86_64.iso
cp "$full.sha256" build/subarchy-net-copy-x86_64.iso.sha256
if "$script" --out dup 0.0.0 "$full" build/subarchy-net-copy-x86_64.iso 2>err.out; then fail "same image twice accepted"; fi
grep -q 'record the same hash' err.out || fail "no message for the same image twice"
if [ -e swap ] || [ -e dup ]; then fail "files written for refused inputs"; fi

# Missing .sha256 and a bad version.
rm build/subarchy-full-ok-x86_64.iso.sha256
if "$script" --out x 0.0.0 build/subarchy-full-ok-x86_64.iso "$net" 2>/dev/null; then fail "missing .sha256 accepted"; fi
if "$script" --out x v0 "$full" "$net" 2>/dev/null; then fail "bad version accepted"; fi

# The fingerprint comes from a public key file.
if command -v gpg >/dev/null; then
  export GNUPGHOME=$work/gnupg
  mkdir -m 700 "$GNUPGHOME"
  gpg --batch --quiet --passphrase '' --quick-generate-key 'Release Test <test@example.invalid>' ed25519 sign never 2>/dev/null
  gpg --armor --export >pub.asc 2>/dev/null
  fpr=$(gpg --with-colons --list-keys 2>/dev/null | awk -F: '$1 == "fpr" {print $10; exit}')
  "$script" --out keyed --key pub.asc 0.0.0 "$full" "$net" >keyed.out
  grep -q -- "--local-user $fpr " keyed.out || fail "fingerprint missing from the printed command"
else
  echo "prepare-release-test: gpg not installed, key case skipped"
fi

echo "prepare-release-test: ok"
