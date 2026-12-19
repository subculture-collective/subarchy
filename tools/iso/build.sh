#!/usr/bin/env bash
# Builds the Subarchy install ISO:
#   1. builds the subarchy package with makepkg into a local repository;
#   2. copies iso/profile, pointing its [subarchy] repository at that path;
#   3. runs mkarchiso (needs root) with a work directory outside the checkout.
#
# One profile, two images (#329), each built by its own mkarchiso run:
#   full  subarchy-full-<date>-x86_64.iso: the whole install set in
#         /opt/subarchy/repo, so it installs with no network (ADR 0049);
#   net   subarchy-net-<date>-x86_64.iso: no repository; it installs from
#         the stable channel's servers.
#
# Usage: tools/iso/build.sh [out-dir]       (default: build/iso)
#        tools/iso/build.sh --package-only  (step 1 only, for make install-test)
# Env:   SUBARCHY_ISO_WORK      mkarchiso work dir (default /var/tmp/subarchy-iso-work)
#        SUBARCHY_ISO_EDITIONS  the images to build (default "full net")
set -euo pipefail

root=$(git rev-parse --show-toplevel)
# The source commit's time, not the build's, dates the package and the image,
# its name included (#376). sudo drops it, so mkarchiso is handed it again.
SOURCE_DATE_EPOCH=$(git -C "$root" log -1 --format=%ct)
export SOURCE_DATE_EPOCH
package_only=0
if [[ ${1:-} == --package-only ]]; then
  package_only=1
  shift
fi
out=$(realpath -m "${1:-$root/build/iso}")
work=${SUBARCHY_ISO_WORK:-/var/tmp/subarchy-iso-work}
repo="$root/build/repo"
profile="$root/build/iso-profile"
read -ra editions <<<"${SUBARCHY_ISO_EDITIONS:-full net}"
((${#editions[@]})) || { echo "build.sh: SUBARCHY_ISO_EDITIONS names no image" >&2; exit 1; }
full=0
for edition in "${editions[@]}"; do
  case $edition in
    full) full=1 ;;
    net) ;;
    *) echo "build.sh: unknown image $edition (full or net)" >&2; exit 1 ;;
  esac
done

# Arch's packages, for the live system and the install set alike, come from
# the dated snapshot (ADR 0026), so the live kernel is the installed one.
snapshot=$(cat "$root/default/pacman/snapshot")
[[ $snapshot =~ ^[0-9]{4}/[0-9]{2}/[0-9]{2}$ ]] || { echo "build.sh: invalid snapshot date in default/pacman/snapshot" >&2; exit 1; }
# Pacman expands its own repository and architecture placeholders.
# shellcheck disable=SC2016
arch_server="https://archive.archlinux.org/repos/$snapshot/\$repo/os/\$arch"

((package_only)) || command -v mkarchiso >/dev/null || { echo "build.sh: mkarchiso not found (pacman -S archiso)" >&2; exit 1; }

# Adds every package in build/repo to its databases, then rewrites the two:
# repo-add dates their entries by the clock, and two builds must give the
# same subarchy.db (#381).
index_repo() {
  local kind tree="$root/build/repo-db"
  repo-add --quiet "$repo/subarchy.db.tar.gz" "$repo"/*.pkg.tar.zst >/dev/null
  for kind in db files; do
    rm -rf -- "$tree"
    mkdir -- "$tree"
    tar -C "$tree" -xf "$repo/subarchy.$kind.tar.gz"
    (cd "$tree" && tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner \
      --mode=u=rwX,go=rX -c -- *) | gzip -n >"$tree.tar.gz"
    mv -- "$tree.tar.gz" "$repo/subarchy.$kind.tar.gz"
  done
  rm -rf -- "$tree"
}

echo ">> building the subarchy package"
mkdir -p "$repo"
# makepkg's build directory must sit outside the checkout: the package's
# check() runs `go test ./...`, which would walk into makepkg's pkg/ tree.
# The same path every time: the package's .BUILDINFO records it (#381).
mkbuild=$work-makepkg
cleanup() { rm -rf -- "$mkbuild"; }
cleanup
mkdir -p -- "$mkbuild"
trap cleanup EXIT
# An earlier build left in a reused build directory must not win: pkgrel is
# the commit count, which can go down (a branch squashed into main), and
# pacman would then put the older, higher-numbered package on the image.
rm -f -- "$repo"/subarchy-[0-9]*.pkg.tar.zst
nodeps=()
pacman -T go >/dev/null 2>&1 || nodeps=(--nodeps)
(
  cd "$root/packaging/subarchy"
  BUILDDIR="$mkbuild" PKGDEST="$repo" \
    makepkg --force --cleanbuild --noconfirm "${nodeps[@]}"
) >"$root/build/makepkg.log" 2>&1 || { tail -30 "$root/build/makepkg.log" >&2; exit 1; }
# Every package in the repository joins the database: the vendored rebuilds
# (packaging/aur/build.sh) land here too, and pacstrap in the installer sees
# only what the database lists, not what sits beside it.
index_repo
# A package Subarchy builds itself that the install lists or the hardware
# catalog name must be in the repository now; otherwise the installer fails
# late, inside the VM, and the offline set cannot resolve it.
# In a variable first: a failed `subcult-hw` inside a process substitution
# would go unnoticed and leave the hardware packages out of the offline set.
hw_all=$(cd "$root" && go run ./cmd/subcult-hw packages --all)
mapfile -t install_set < <(sed 's/#.*//; /^[[:space:]]*$/d' "$root"/install/packages/*.txt; printf '%s\n' "$hw_all")
missing=()
for dir in "$root"/packaging/*/ "$root"/packaging/aur/*/; do
  [[ -f $dir/PKGBUILD ]] || continue
  name=$(bash -c "source '$dir/PKGBUILD'; echo \"\${pkgname[0]}\"")
  printf '%s\n' "${install_set[@]}" | grep -qx "$name" || continue
  compgen -G "$repo/$name-[0-9]*.pkg.tar.zst" >/dev/null || missing+=("$name")
done
((${#missing[@]} == 0)) || { echo "build.sh: not in build/repo: ${missing[*]} (run packaging/aur/build.sh ${missing[*]})" >&2; exit 1; }
((package_only)) && exit 0

# The linux-zen the snapshot holds: the live system boots it, the install set
# takes it, and the boot test checks `uname -r` against it. A private database
# leaves the host's alone. -Syy: a database kept from an earlier build may be
# newer than the snapshot's, and pacman would not fetch an older one. pacman
# -Si translates its field names, hence LC_ALL=C. Arch does not sign its
# databases, so the archive has no core.db.sig: DatabaseOptional.
snapshot_db="$root/build/snapshot-db"
mkdir -p "$snapshot_db"
cat >"$root/build/snapshot-pacman.conf" <<EOF
[options]
Architecture = auto
SigLevel = Required DatabaseOptional
DisableDownloadTimeout

[core]
Server = $arch_server

[extra]
Server = $arch_server
EOF
# Three tries a minute apart: the archive drops connections for minutes at a
# time (#345), and pacman's 10 s connect timeout is not lifted by
# DisableDownloadTimeout (Gitea run 23593, 2026-11-29).
synced=0
for try in 1 2 3; do
  if { sudo pacman --config "$root/build/snapshot-pacman.conf" --dbpath "$snapshot_db" -Syy; } >"$root/build/snapshot-sync.log" 2>&1; then
    synced=1
    break
  fi
  echo "build.sh: syncing the snapshot databases failed (try $try of 3)" >&2
  ((try == 3)) || sleep 60
done
((synced)) || { tail -20 "$root/build/snapshot-sync.log" >&2; echo "build.sh: syncing the snapshot databases failed" >&2; exit 1; }
sudo chown -R "$(id -u):$(id -g)" "$snapshot_db"
zen=$(LC_ALL=C pacman --config "$root/build/snapshot-pacman.conf" --dbpath "$snapshot_db" -Si linux-zen | awk '$1 == "Version" {print $3; exit}')
[[ -n $zen ]] || { echo "build.sh: linux-zen is not in the snapshot $snapshot" >&2; exit 1; }
echo ">> snapshot $snapshot, linux-zen $zen"

if ((full)); then
  echo ">> downloading the install set into the repository"
  # Everything the installer may pacstrap (ADR 0049): the install lists and
  # every hardware package `subcult hw` can pick, with their dependencies,
  # from the mirrors into the same repository, so the full image installs
  # with no network. A private database makes pacman resolve the whole
  # closure; files already in build/repo are not fetched again. The net
  # image does not need them.
  offline_db="$root/build/offline-db"
  mkdir -p "$offline_db"
  cat >"$root/build/offline-pacman.conf" <<EOF
[options]
Architecture = auto
SigLevel = Required DatabaseOptional
DisableDownloadTimeout
DBPath = $offline_db
CacheDir = $repo

[subarchy]
SigLevel = Optional TrustAll
Server = file://$repo

[core]
Server = $arch_server

[extra]
Server = $arch_server
EOF
  download_log="$root/build/offline-download.log"
  # -Syy, as above.
  if ! { sudo pacman --config "$root/build/offline-pacman.conf" -Syyw --noconfirm "${install_set[@]}"; } >"$download_log" 2>&1; then
    tail -20 "$download_log" >&2
    echo "build.sh: downloading the install set failed" >&2
    exit 1
  fi
  sudo chown -R "$(id -u):$(id -g)" "$repo" "$offline_db"
  index_repo
  # [subarchy] comes first above, so a linux-zen left in build/repo by an
  # earlier build would win over the snapshot's, and the image would install
  # another kernel than the one it boots.
  kernels=("$repo"/linux-zen-[0-9]*.pkg.tar.zst)
  [[ ${#kernels[@]} == 1 && ${kernels[0]##*/} == linux-zen-"$zen"-* ]] ||
    { echo "build.sh: build/repo holds ${kernels[*]##*/}, not the snapshot's linux-zen $zen; remove build/repo and build again" >&2; exit 1; }
  echo "   $(find "$repo" -name '*.pkg.tar.zst' | wc -l) packages, $(du -sh "$repo" | cut -f1)"
fi

mkdir -p "$out"
# Where mkarchiso's pacstrap keeps the package files it installs.
mapfile -t caches < <(pacman-conf CacheDir)
for edition in "${editions[@]}"; do
  echo ">> preparing the profile ($edition)"
  # A fresh copy each time: the net image must not keep the full one's repository.
  rm -rf -- "$profile"
  mkdir -p "$profile"
  cp -a --no-preserve=ownership "$root/iso/profile/." "$profile/"
  sed -i "s|@LOCAL_REPO@|$repo|; s|@ARCH_SERVER@|$arch_server|" "$profile/pacman.conf"
  # The file name says which image it is.
  printf 'iso_name="subarchy-%s"\n' "$edition" >>"$profile/profiledef.sh"
  # The installer and its package lists, run as `subarchy-install` on the image.
  lib="$profile/airootfs/usr/local/lib/subarchy-install"
  mkdir -p "$lib" "$profile/airootfs/usr/local/bin"
  cp -a --no-preserve=ownership "$root/install/subarchy-install" "$root/install/packages" "$lib/"
  ln -sfn ../lib/subarchy-install/subarchy-install "$profile/airootfs/usr/local/bin/subarchy-install"
  # The repository: Subarchy's own packages and the whole install set, so
  # the full image installs with no network (ADR 0049); subarchy-setup
  # points SUBARCHY_REPO here and the installer uses it as a package cache
  # online. Without it, subarchy-setup and the installer take the image for
  # the net one.
  if [[ $edition == full ]]; then
    mkdir -p "$profile/airootfs/opt/subarchy/repo"
    cp -L "$repo"/*.pkg.tar.zst "$repo"/subarchy.db "$repo"/subarchy.files "$profile/airootfs/opt/subarchy/repo/"
  fi

  # mksquashfs sizes itself from the machine: a thread per CPU and a quarter of
  # the RAM. In a container limited below that (the CI runner: 4 of 24 CPUs,
  # 8 of 60 GiB) it is killed for memory, so it gets the container's limits.
  memory_limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
  if [[ $memory_limit =~ ^[0-9]+$ ]]; then
    printf "airootfs_image_tool_options+=('-processors' '%s' '-mem' '%sM')\n" \
      "$(nproc)" "$((memory_limit / 4 / 1048576))" >>"$profile/profiledef.sh"
  fi

  echo ">> running mkarchiso for the $edition image (work: $work, out: $out)"
  # A work directory left by a failed build makes mkarchiso skip the steps
  # it had done, with the pacman.conf and packages of that build; the
  # image built before this one left its own.
  if [[ -d $work ]]; then
    sudo rm -rf -- "$work"
  fi
  sudo env SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" mkarchiso -v -r -w "$work" -o "$out" "$profile"
  # Beside the image, named after it: the kernel the boot test expects, and
  # what went into the live root with versions. Every repository is pinned
  # (the snapshot, and the local one built from the commit), so two builds of
  # one commit resolve the same packages; the list lets two runs be diffed.
  # mkarchiso -r has removed $work, so the list comes from the image.
  # The newest of this image, as the Makefile's newest_iso picks it; the
  # names are build.sh's own.
  # shellcheck disable=SC2012
  iso=$(ls -t "$out"/subarchy-"$edition"-*.iso | head -1)
  printf '%s\n' "$zen" >"${iso%.iso}.kernel"
  bsdtar -xOf "$iso" subarchy/pkglist.x86_64.txt | sort >"${iso%.iso}.pkglist.txt" ||
    echo "build.sh: no package list in $iso" >&2
  # What went into the image, with hashes (#376); a missing part fails here.
  inputs=(--edition "$edition" --snapshot "$snapshot" --pkglist "${iso%.iso}.pkglist.txt"
    --database "$snapshot_db/sync/core.db" --database "$snapshot_db/sync/extra.db"
    --database "$repo/subarchy.db")
  for dir in "${caches[@]}" "$repo"; do inputs+=(--cache "$dir"); done
  [[ $edition != full ]] || inputs+=(--repository "$profile/airootfs/opt/subarchy/repo")
  python3 "$root/tools/iso/manifest.py" "${inputs[@]}" "${iso%.iso}.manifest.json"
done
sudo chown "$(id -u):$(id -g)" "$out"/*.iso
ls -l "$out"/*.iso
