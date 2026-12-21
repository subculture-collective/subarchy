#!/usr/bin/env bash
# NetworkManager dispatcher script (#369): when the network comes up, fetch
# any package database this machine has none of. One missing database makes
# pacman refuse every install, and a new system starts without [subarchy]
# and [multilib]: the installer has only the image's unsigned copy of the
# first, which it deletes, and an offline install cannot fetch either.
#
# Databases that exist are never refreshed here; `subcult update` does that
# together with the upgrade.
set -euo pipefail

mapfile -t repos < <(pacman-conf --repo-list)
dbpath=$(pacman-conf DBPath)
dbpath=${dbpath%/}
missing=()
for repo in "${repos[@]}"; do
  [[ -s $dbpath/sync/$repo.db ]] || missing+=("$repo")
done
((${#missing[@]})) || exit 0

case ${1:-}:${2:-} in
  fetch:) ;;
  # NetworkManager waits for its scripts, so the download runs as a unit of
  # its own. A second start while it runs fails, which is fine.
  *:up | *:connectivity-change)
    systemd-run --quiet --collect --no-block --unit=subcult-package-databases \
      --description="Fetch missing package databases" -- "$0" fetch 2>/dev/null || true
    exit 0
    ;;
  *) exit 0 ;;
esac

# Downloaded beside the real ones, so a pacman the user runs meanwhile finds
# no lock. pacman's download user has to get through the folder.
work=$(mktemp -d "$dbpath/.subcult-databases.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
chmod 711 "$work"
for try in 1 2 3; do
  if pacman -Sy --dbpath "$work" --logfile /dev/null --noprogressbar; then
    break
  elif ((try == 3)); then
    echo "could not fetch the package databases; trying again when the network next comes up" >&2
    exit 1
  fi
  sleep "$((try * 5))"
done
mkdir -p "$dbpath/sync"
for repo in "${missing[@]}"; do
  # The signature first: pacman refuses [subarchy] without it.
  for file in "$repo.db.sig" "$repo.db"; do
    [[ ! -e $work/sync/$file || -s $dbpath/sync/$repo.db ]] || mv -f -- "$work/sync/$file" "$dbpath/sync/$file"
  done
done
echo "fetched the package databases: ${missing[*]}"
