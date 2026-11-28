#!/usr/bin/env bash
# Prepare the release files from the retained, qualified ISO builds (#351).
#
#   prepare-release.sh [--out DIR] [--key PUBKEY.asc] VERSION FULL.iso NET.iso
#
# Copies (never moves) the full and net images to their release names,
#   subarchy-VERSION-x86_64.iso        (full)
#   subarchy-VERSION-net-x86_64.iso    (net)
# checks each copy's SHA-256 against the build's FULL.iso.sha256 / NET.iso.sha256
# so the bytes are the qualified ones, writes SHA256SUMS beside them and prints
# the gpg command the owner runs on soyuz. It signs nothing, reads no private
# key and uses no network. It refuses to overwrite any release file. Procedure:
# docs/release-procedure.md.
set -euo pipefail

usage() { echo "usage: ${0##*/} [--out DIR] [--key PUBKEY.asc] VERSION FULL.iso NET.iso" >&2; exit 2; }
die() { echo "prepare-release: $*" >&2; exit 1; }

out=""
key=""
while [ $# -gt 0 ]; do
  case $1 in
    --out) [ $# -ge 2 ] || usage; out=$2; shift 2 ;;
    --key) [ $# -ge 2 ] || usage; key=$2; shift 2 ;;
    -h | --help) usage ;;
    --) shift; break ;;
    -*) usage ;;
    *) break ;;
  esac
done
[ $# -eq 3 ] || usage
version=$1 full=$2 net=$3
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version must look like 0.0.0, got '$version'"
out=${out:-release-$version}

full_name=subarchy-$version-x86_64.iso
net_name=subarchy-$version-net-x86_64.iso

for f in "$full" "$net"; do
  [ -f "$f" ] || die "no such file: $f"
  [ -f "$f.sha256" ] || die "no build checksum: $f.sha256"
done

# The first field of the build's .sha256 is the hash the build recorded.
recorded() { awk 'NR==1 {print $1}' "$1.sha256"; }
for f in "$full" "$net"; do
  [[ $(recorded "$f") =~ ^[0-9a-f]{64}$ ]] || die "$f.sha256 does not start with a SHA-256 hash"
done

# Everything is checked before anything is written.
for f in "$full_name" "$net_name" SHA256SUMS SHA256SUMS.asc; do
  if [ -e "$out/$f" ] || [ -L "$out/$f" ]; then die "refusing to overwrite $out/$f"; fi
done

fingerprint="<RELEASE-KEY-FINGERPRINT>"
if [ -n "$key" ]; then
  [ -f "$key" ] || die "no such public key file: $key"
  command -v gpg >/dev/null || die "--key needs gpg to read the fingerprint"
  fingerprint=$(gpg --show-keys --with-colons "$key" | awk -F: '$1 == "fpr" {print $10; exit}')
  [[ $fingerprint =~ ^[0-9A-F]{40}$ ]] || die "could not read a fingerprint from $key"
fi

mkdir -p "$out"

copy_checked() { # source dest-name
  local src=$1 dest=$out/$2 want got
  want=$(recorded "$src")
  cp --no-clobber -- "$src" "$dest"
  got=$(sha256sum -- "$dest" | awk '{print $1}')
  if [ "$got" != "$want" ]; then
    rm -f -- "$dest"
    die "$src: copy hashes to $got, the build recorded $want; copy removed"
  fi
}
copy_checked "$full" "$full_name"
if ! (copy_checked "$net" "$net_name"); then
  rm -f -- "$out/$full_name"
  exit 1
fi

(cd "$out" && sha256sum -- "$full_name" "$net_name" >SHA256SUMS && sha256sum --check --strict SHA256SUMS)

cat <<MSG

Release files in $out:
  $full_name
  $net_name
  SHA256SUMS

Run on soyuz, in a copy of that directory, after #263 (the signing key's second copy):

  gpg --armor --detach-sign --local-user $fingerprint --output SHA256SUMS.asc SHA256SUMS
  gpg --verify SHA256SUMS.asc SHA256SUMS

The GitHub release gets SHA256SUMS and SHA256SUMS.asc only. The ISOs go to object
storage; see docs/release-procedure.md.
MSG
