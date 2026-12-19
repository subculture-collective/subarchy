#!/usr/bin/env bash
# The installer's checks that need no disk: what it refuses before wiping,
# and that a failed hardware detection stops it. Sources the installer and
# replaces the programs it asks.
# The functions and variables below stand in for programs and state the
# sourced installer reads.
# pacman's own $repo and $arch placeholders are written literally.
# shellcheck disable=SC2317,SC2329,SC2034,SC2016
set -euo pipefail

root=$(git rev-parse --show-toplevel)
fail() { echo "installer-check-test: $*" >&2; exit 1; }

# shellcheck source=/dev/null
source "$root/install/subarchy-install"
set +e # the installer's own `set -e` would end the test at the first expected failure

# A disk with an active LVM volume group, a RAID member and an open LUKS
# volume, as the live image leaves them after starting what it found.
lsblk() {
  printf '%s\n' "disk sda" "part sda1" "part sda2" "lvm  vg0-root" "raid1 md0" "crypt backup"
}
[[ $(busy_volumes /dev/sda | tr '\n' ' ') == "vg0-root md0 backup " ]] || fail "busy volumes: $(busy_volumes /dev/sda | tr '\n' ' ')"
lsblk() { printf '%s\n' "disk sda" "part sda1"; }
[[ -z $(busy_volumes /dev/sda) ]] || fail "a plain disk was reported busy"

# Hardware detection that fails must end the install, not install nothing.
subcult-hw() { echo "partial"; return 3; }
out=$( (hardware_list packages) 2>&1) && fail "a failed hardware detection was accepted: $out"
[[ $out == *"hardware detection failed"* ]] || fail "failure message: $out"
subcult-hw() { printf '%s\n' intel-ucode thermald; }
[[ $(hardware_list packages | tr '\n' ' ') == "intel-ucode thermald " ]] || fail "hardware list"
subcult-hw() { :; }
[[ -z $(hardware_list services) ]] || fail "no services must give no lines"

# Nothing to close when this run opened nothing; after an open, the volume
# is closed.
closed=0
cryptsetup() { [[ $1 == close && $2 == root ]] && closed=1; }
umount() { :; }
target=/nonexistent
luks_open=0
close_after_failure
((closed == 0)) || fail "closed a volume this run did not open"
luks_open=1
close_after_failure
((closed == 1)) || fail "the encrypted volume was left open after a failure"

# A locale must be spelled as locale.gen lists it.
gen=$(mktemp)
printf '%s\n' "# comment" "#de_DE.UTF-8 UTF-8  " "#de_DE ISO-8859-1  " "en_US.UTF-8 UTF-8  " >"$gen"
(SUBARCHY_LOCALE_GEN=$gen check_locale de_DE.UTF-8) 2>/dev/null || fail "a listed locale was refused"
(SUBARCHY_LOCALE_GEN=$gen check_locale en_US.UTF-8) 2>/dev/null || fail "an enabled locale was refused"
out=$( (SUBARCHY_LOCALE_GEN=$gen check_locale de_DE.utf8) 2>&1) && fail "de_DE.utf8 was accepted"
[[ $out == *"not in locale.gen"* ]] || fail "locale message: $out"
(SUBARCHY_LOCALE_GEN=$gen check_locale "") 2>/dev/null && fail "an empty locale was accepted"
rm -f -- "$gen"

# An install from the mirrors that fails (an old image, a package signed with
# a key newer than its keyring) is tried again from the image's repository
# alone; without one, the same servers are asked up to three times.
# This is the full image: it carries a repository.
image_repo=$(mktemp -d)
echo db >"$image_repo/subarchy.db"
step() { :; }
mirrors_reachable() { return 0; }
subcult-hw() { echo amd-ucode; }
calls=$(mktemp)
retry_wait=0
here=$root/install
conf[DISK]=$image_repo/sentinel
echo untouched >"${conf[DISK]}"
before=$(sha256sum "${conf[DISK]}")
conf[SUBARCHY_REPO]=https://packages.example/subarchy
# Non-Arch development hosts lack the live image's pacman.conf.
sed() {
  if [[ ${2:-} == /etc/pacman.conf ]]; then echo '[options]'; else command sed "$@"; fi
}
pacman() { echo "error: failed to synchronize extra.db" >&2; return 1; }
out=$( (preflight_packages; echo wiped >"${conf[DISK]}") 2>&1)
[[ $out == *"subarchy-install: error:"*extra.db* && $(sha256sum "${conf[DISK]}") == "$before" ]] ||
  fail "database failure reached partitioning: $out"

pacman() { echo "error: invalid database signature" >&2; return 1; }
out=$( (preflight_packages; echo wiped >"${conf[DISK]}") 2>&1)
[[ $out == *"invalid database signature"* && $(sha256sum "${conf[DISK]}") == "$before" ]] ||
  fail "signature failure reached partitioning: $out"

pacman() {
  [[ $* == *" -Sy" ]] && return 0
  echo "error: target not found: amd-ucode" >&2
  return 1
}
out=$( (preflight_packages; echo wiped >"${conf[DISK]}") 2>&1)
[[ $out == *"subarchy-install: error:"*amd-ucode* && $(sha256sum "${conf[DISK]}") == "$before" ]] ||
  fail "missing hardware package reached partitioning: $out"

conf[SUBARCHY_REPO]=file://$image_repo
echo payload >"$image_repo/child.pkg.tar.zst"
digest=$(sha256sum "$image_repo/child.pkg.tar.zst")
pacman() {
  if [[ $* == *" -Sy" ]]; then
    if grep -q '^\[core\]' "$2"; then
      [[ ${broken_archive:-0} == 0 ]]
    else
      [[ ${partial_repo:-0} == 0 ]]
    fi
    return
  fi
  [[ " $* " == *" base "* && " $* " == *" hyprland "* && " $* " == *" curl "* && " $* " == *" amd-ucode "* ]] ||
    return 1
  echo "subarchy ${digest%% *} child.pkg.tar.zst"
}
echo truncated >"$image_repo/child.pkg.tar.zst"
out=$( (preflight_packages; echo wiped >"${conf[DISK]}") 2>&1)
[[ $out == *"subarchy-install: error:"*child.pkg.tar.zst* && $(sha256sum "${conf[DISK]}") == "$before" ]] ||
  fail "corrupt dependency reached partitioning: $out"
echo payload >"$image_repo/child.pkg.tar.zst"
pacstrap() { # records whether this call had the mirrors; fails while it has
  if grep -q '^\[core\]' "$2"; then echo mirrors >>"$calls"; return 1; fi
  echo image >>"$calls"
}
conf[SUBARCHY_REPO]=file://$image_repo
(preflight_packages; pacstrap_packages) >/dev/null 2>&1 || fail "the install did not fall back to the image's repository"
[[ $(tr '\n' ' ' <"$calls") == "mirrors image " ]] || fail "pacstrap calls: $(tr '\n' ' ' <"$calls")"
: >"$calls"
# A successful connectivity probe can still be followed by a broken extra.db.
(broken_archive=1; preflight_packages; pacstrap_packages) >/dev/null 2>&1 ||
  fail "a broken archive prevented the verified offline install"
[[ $(<"$calls") == image ]] || fail "pacstrap retried the broken archive"
: >"$calls"
# An explicit local build may contain only Subarchy's own packages.
mkdir "$image_repo/partial"
cp "$image_repo/child.pkg.tar.zst" "$image_repo/partial/"
(partial_repo=1; conf[SUBARCHY_REPO]=file://$image_repo/partial; preflight_packages; pacstrap_packages) >/dev/null 2>&1 &&
  fail "a partial repository was used as a complete fallback"
[[ $(sort -u "$calls") == mirrors ]] || fail "partial override needs online resolution"
: >"$calls"
conf[SUBARCHY_REPO]=https://packages.example/subarchy
(preflight_packages; pacstrap_packages) >/dev/null 2>&1 && fail "a failed install without the image's repository was reported as done"
[[ $(tr '\n' ' ' <"$calls") == "mirrors mirrors mirrors " ]] || fail "pacstrap calls without the image's repository: $(tr '\n' ' ' <"$calls")"
: >"$calls"
# One dropped download is not the end of a network install.
(
  pacstrap() { echo try >>"$calls"; (($(wc -l <"$calls") > 1)); }
  preflight_packages
  pacstrap_packages
) >/dev/null 2>&1 || fail "a network install was not tried again after a dropped download"
[[ $(wc -l <"$calls") == 2 ]] || fail "a network install went on after it succeeded"
: >"$calls"
(conf[OFFLINE]=1; preflight_packages; pacstrap_packages) >/dev/null 2>&1 || fail "OFFLINE override failed"
[[ $(<"$calls") == image ]] || fail "OFFLINE used the archive"
: >"$calls"
mirrors_reachable() { return 1; }
conf[SUBARCHY_REPO]=file://$image_repo
(preflight_packages; pacstrap_packages) >/dev/null 2>&1 || fail "an offline install failed"
[[ $(tr '\n' ' ' <"$calls") == "image " ]] || fail "an offline install asked the mirrors: $(tr '\n' ' ' <"$calls")"
: >"$calls"
# The full image never stops for want of a network.
conf[OFFLINE]=1
snapshot_file=$(mktemp)
echo 2026/11/15 >"$snapshot_file"
(check_sources) 2>/dev/null || fail "the full image refused OFFLINE=1"
rm -f -- "$snapshot_file"
conf[OFFLINE]=""

# The network-install image (#329): no repository on the image. Sourced
# again for the real mirrors_reachable; pacstrap and subcult-hw stay stubbed.
rm -rf -- "$image_repo"
# shellcheck source=/dev/null
source "$root/install/subarchy-install"
set +e
image_repo=/nonexistent
step() { :; }
snapshot_file=$(mktemp)
echo 2026/11/15 >"$snapshot_file"
conf[DISK]=/dev/vda
conf[SUBARCHY_REPO]='https://git.subcult.tv/api/packages/subculture-collective/arch/stable/$arch'
# No server answers: it stops with a clear message before the disk is touched.
curl() { return 7; }
out=$( (check_sources) 2>&1) && fail "a network install with no server was accepted"
[[ $out == *"no answer from the Arch Linux Archive (https://archive.archlinux.org/repos/2026/11/15/core/os/x86_64/core.db)"*"Nothing on /dev/vda was changed."* ]] ||
  fail "no-server message: $out"
# It asks the archive at the snapshot date and the registry.
asked=$(mktemp)
curl() { echo "${@: -1}" >>"$asked"; }
(check_sources) || fail "a network install with the servers answering was refused"
[[ $(tr '\n' ' ' <"$asked") == "https://archive.archlinux.org/repos/2026/11/15/core/os/x86_64/core.db https://git.subcult.tv/api/packages/subculture-collective/arch/stable/x86_64/subarchy.db " ]] ||
  fail "servers asked: $(tr '\n' ' ' <"$asked")"
# The archive alone answering is not enough.
curl() { [[ ${*: -1} == https://archive.* ]]; }
out=$( (check_sources) 2>&1) && fail "a network install was accepted with the registry not answering"
[[ $out == *"no answer from Subarchy's package server (https://git.subcult.tv/"*"/stable/x86_64/subarchy.db)"* ]] ||
  fail "registry message: $out"
# A local [subarchy] repository (the VM test's own build) needs only the archive.
conf[SUBARCHY_REPO]=file:///run/src/build/repo
(check_sources) || fail "a local [subarchy] repository needed the registry"
# OFFLINE=1 cannot work without packages on the image.
conf[OFFLINE]=1
out=$( (check_sources) 2>&1) && fail "OFFLINE=1 was accepted on the network-install image"
[[ $out == *"OFFLINE=1 needs the full image"* ]] || fail "OFFLINE message: $out"
conf[OFFLINE]=""
# No snapshot date, no install.
echo nonsense >"$snapshot_file"
out=$( (check_sources) 2>&1) && fail "a bad snapshot date was accepted"
[[ $out == *"no Arch snapshot date"* ]] || fail "snapshot message: $out"
echo 2026/11/15 >"$snapshot_file"
# pacman's configuration: Arch from the archive at the snapshot, the
# registry with signatures required, no mirrorlist; three tries in all.
snapshot=2026/11/15
conf[SUBARCHY_REPO]='https://git.subcult.tv/api/packages/subculture-collective/arch/stable/$arch'
pc=$(pacman_conf 1 2>/dev/null)
for line in 'Server = https://archive.archlinux.org/repos/2026/11/15/$repo/os/$arch' '[subarchy]' 'SigLevel = Required' \
  'Server = https://git.subcult.tv/api/packages/subculture-collective/arch/stable/$arch' DisableDownloadTimeout; do
  grep -qxF -- "$line" <<<"$pc" || fail "network pacman.conf lacks $line: $pc"
done
[[ $(grep -c '^Server = https://archive' <<<"$pc") == 2 && $pc != *mirrorlist* ]] || fail "network pacman.conf: $pc"
mirrors_reachable() { fail "asked the mirrors again after check_sources"; }
here=$root/install
out=$( (preflight_packages; pacstrap_packages) 2>&1) && fail "a failed network install was reported as done"
[[ $(tr '\n' ' ' <"$calls") == "mirrors mirrors mirrors " ]] || fail "network install pacstrap calls: $(tr '\n' ' ' <"$calls")"
[[ $out == *"installing from the network: Subarchy's packages from https://git.subcult.tv/"*"snapshot of 2026/11/15"* ]] ||
  fail "network install message: $out"
# The full image online installs from the same snapshot the system then
# follows (ADR 0026), not from the rolling mirrors: it reads the snapshot
# date too, asks the archive, and its repository stays a cache.
image_repo=$(mktemp -d)
echo db >"$image_repo/subarchy.db"
conf[SUBARCHY_REPO]=file:///run/archiso/bootmnt/subarchy/repo
snapshot=""
check_sources || fail "the full image refused an install with a snapshot date"
[[ $snapshot == 2026/11/15 ]] || fail "the full image did not read the snapshot date: ${snapshot:-none}"
# A full image with no snapshot date stops before the disk is touched.
echo nonsense >"$snapshot_file"
out=$( (check_sources) 2>&1) && fail "the full image accepted a bad snapshot date"
[[ $out == *"no Arch snapshot date"* ]] || fail "full image snapshot message: $out"
full_repo=$image_repo
unset -f mirrors_reachable
# shellcheck source=/dev/null
source "$root/install/subarchy-install"
set +e
image_repo=$full_repo
step() { :; }
snapshot=2026/11/15
conf[SUBARCHY_REPO]=file:///run/archiso/bootmnt/subarchy/repo
: >"$asked"
curl() { echo "${@: -1}" >>"$asked"; }
mirrors_reachable || fail "the full image found no archive"
[[ $(tr '\n' ' ' <"$asked") == "https://archive.archlinux.org/repos/2026/11/15/core/os/x86_64/core.db " ]] ||
  fail "full image asked: $(tr '\n' ' ' <"$asked")"
pc=$(pacman_conf 1 2>/dev/null)
for line in 'Server = https://archive.archlinux.org/repos/2026/11/15/$repo/os/$arch' DisableDownloadTimeout \
  'CacheDir = /run/archiso/bootmnt/subarchy/repo'; do
  grep -qxF -- "$line" <<<"$pc" || fail "full online pacman.conf lacks $line: $pc"
done
[[ $(grep -c '^Server = https://archive' <<<"$pc") == 2 && $pc != *mirrorlist* ]] || fail "full online pacman.conf: $pc"
# Offline, the image's repository alone.
pc=$(pacman_conf 0 2>/dev/null)
[[ $pc != *"[core]"* && $pc != *archive* ]] || fail "full offline pacman.conf: $pc"
rm -rf -- "$full_repo"
unset -f curl
rm -f -- "$calls" "$asked" "$snapshot_file"
unset -f pacman

# All keyboard drivers go into the initramfs: the hook before autodetect,
# which would keep only those of the keyboards present during the install.
hooks=$(grep -o '^HOOKS=([^)]*)' "$root/install/subarchy-install")
[[ $hooks == *" keyboard autodetect "* ]] || fail "keyboard must come before autodetect: $hooks"

# A wrong disk passphrase asks again instead of ending in the initrd's
# emergency shell after three tries.
grep -q 'rd\.luks\.options=discard,tries=0 ' "$root/install/subarchy-install" || fail "the kernel command line has no tries=0"

# pacstrap runs the target's pacman hooks, so limine-mkinitcpio-hook's
# override replaces mkinitcpio's own and the kernels are built once.
target=/mnt/target
[[ $(pacman_conf 0 2>/dev/null | grep '^HookDir') == "HookDir = /mnt/target/etc/pacman.d/hooks/" ]] ||
  fail "pacman.conf for pacstrap: $(pacman_conf 0 2>/dev/null | grep '^HookDir' || echo 'no HookDir')"

# Boot entries left by earlier installs: only Limine's or Subarchy's whose
# partition is gone are removed. This install's entry, another system's,
# the firmware's own and a foreign entry with a missing partition stay.
lsblk() { printf '%s\n' "AAAAAAAA-1111-4111-8111-111111111111" "bbbbbbbb-2222-4222-8222-222222222222" ""; }
efibootmgr() {
  if [[ $1 == -v ]]; then
    printf '%s\n' "BootCurrent: 0007" "BootOrder: 0003,0001,0002,0004,0005,0006,0007" \
      "Boot0001* Limine	HD(1,GPT,aaaaaaaa-1111-4111-8111-111111111111,0x800,0x800000)/File(\\EFI\\limine\\limine_x64.efi)" \
      "Boot0002* Limine	HD(1,GPT,cccccccc-3333-4333-8333-333333333333,0x800,0x800000)/File(\\EFI\\limine\\limine_x64.efi)" \
      "Boot0003  Subarchy	HD(1,GPT,DDDDDDDD-4444-4444-8444-444444444444,0x800,0x800000)/File(\\EFI\\BOOT\\BOOTX64.EFI)" \
      "Boot0004* Windows Boot Manager	HD(1,GPT,eeeeeeee-5555-4555-8555-555555555555,0x800,0x32000)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)" \
      "Boot0005* ubuntu	HD(1,GPT,bbbbbbbb-2222-4222-8222-222222222222,0x800,0x100000)/File(\\EFI\\ubuntu\\shimx64.efi)" \
      "Boot0006* UEFI: PXE IPv4	PciRoot(0x0)/Pci(0x1f,0x6)/MAC(001122334455,0)/IPv4(0.0.0.0)" \
      "Boot0007* UEFI: USB DISK 3.0	PciRoot(0x0)/Pci(0x14,0x0)/USB(2,0)/HD(2,GPT,ffffffff-6666-4666-8666-666666666666,0x8d0000,0x87000)" \
      "Boot0008* Linux Firmware Updater	HD(1,GPT,cccccccc-3333-4333-8333-333333333333,0x800,0x800000)/File(\\EFI\\subarchy\\fwupdx64.efi)" \
      "Boot0009* Linux Firmware Updater	HD(1,GPT,aaaaaaaa-1111-4111-8111-111111111111,0x800,0x800000)/File(\\EFI\\subarchy\\fwupdx64.efi)" \
      "Boot000A* Linux Firmware Updater	HD(1,GPT,99999999-7777-4777-8777-777777777777,0x800,0x100000)/File(\\EFI\\ubuntu\\fwupdx64.efi)"
  else
    deleted+=("$*")
  fi
}
# Also fwupd's entry for a gone Subarchy ESP (0008), not this install's
# (0009) or another system's (000A).
[[ $(stale_boot_entries | tr '\n' ' ') == "0002 0003 0008 " ]] || fail "stale boot entries: $(stale_boot_entries | tr '\n' ' ')"

# This install's own entry is registered as Subarchy for limine-install to
# find, on the ESP (partition 1) of the resolved disk (#197).
registered=$(mktemp)
efibootmgr() { echo "$*" >"$registered"; }
command() { [[ $* == "-v efibootmgr" ]] || builtin command "$@"; }
readlink() { echo /dev/nvme0n1; }
if [[ -d /sys/firmware/efi/efivars ]]; then
  conf[DISK]=/dev/disk/by-id/nvme-test
  register_boot_entry >/dev/null
  [[ $(<"$registered") == '--quiet --create --disk /dev/nvme0n1 --part 1 --label Subarchy --loader \EFI\limine\limine_x64.efi' ]] ||
    fail "registered boot entry: $(<"$registered")"
fi
unset -f command readlink
rm -f -- "$registered"

# The Wi-Fi network used during the install becomes a NetworkManager
# connection on the new system: mode 600, the passphrase escaped for the
# keyfile format and never in the output (the install log on the screen).
wifi=$(mktemp -d)
target=$wifi/root
psk_file=$wifi/wifi-psk
printf '%s\n' 'pass\word 42 ' >"$psk_file"
conf[WIFI_SSID]="Home Net" conf[WIFI_PSK_FILE]=$psk_file
(check_wifi) || fail "a good Wi-Fi network was refused"
out=$(write_wifi_connection) || fail "write_wifi_connection failed"
keyfile=$target/etc/NetworkManager/system-connections/Home_Net.nmconnection
[[ -f $keyfile && $(stat -c %a "$keyfile") == 600 ]] || fail "keyfile missing or not mode 600: $(ls -l "$keyfile" 2>&1)"
for line in "id=Home Net" "type=wifi" "ssid=Home Net" "key-mgmt=wpa-psk" 'psk=pass\\word 42\s' "method=auto"; do
  grep -qxF -- "$line" "$keyfile" || fail "keyfile lacks $line: $(grep -v '^psk=' "$keyfile")"
done
grep -qE '^uuid=[0-9a-f-]{36}$' "$keyfile" || fail "keyfile has no uuid"
[[ $out == "the installed system joins the Wi-Fi network Home Net" && $out != *word* ]] || fail "output: $out"
# Any other name is written as its bytes; an open network has no security.
conf[WIFI_SSID]="Café 5" conf[WIFI_PSK_FILE]=""
write_wifi_connection >/dev/null
keyfile=$target/etc/NetworkManager/system-connections/Caf___5.nmconnection
grep -qxF "ssid=67;97;102;195;169;32;53;" "$keyfile" || fail "SSID bytes: $(grep '^ssid=' "$keyfile" || true)"
if ! grep -qxF "id=Wi-Fi" "$keyfile" || grep -q wifi-security "$keyfile"; then fail "open network keyfile: $(cat "$keyfile")"; fi
conf[WIFI_SSID]=12345
write_wifi_connection >/dev/null
grep -qxF "ssid=49;50;51;52;53;" "$target/etc/NetworkManager/system-connections/12345.nmconnection" || fail "a digits-only SSID was written as text"
# NetworkManager skips hidden files, so a name starting with a dot is not
# written as one.
conf[WIFI_SSID]=.hidden
write_wifi_connection >/dev/null
[[ -f $target/etc/NetworkManager/system-connections/_hidden.nmconnection ]] ||
  fail "a dot SSID's keyfile: $(ls -A "$target/etc/NetworkManager/system-connections")"
rm -rf -- "$target"
conf[WIFI_SSID]=""
write_wifi_connection
[[ ! -e $target ]] || fail "wrote a connection with no Wi-Fi network in the config"
# Refused before the disk is wiped.
for bad in "|$psk_file" "$(printf 'a\tb')|" "$(printf '%033d' 0)|" "Home|$wifi/missing"; do
  conf[WIFI_SSID]=${bad%%|*} conf[WIFI_PSK_FILE]=${bad#*|}
  (check_wifi) 2>/dev/null && fail "Wi-Fi config accepted: ${bad@Q}"
done
for psk in short "$(printf '%064d' 0)x" "$(printf 'tab\there1')"; do
  printf '%s\n' "$psk" >"$psk_file"
  conf[WIFI_SSID]=Home conf[WIFI_PSK_FILE]=$psk_file
  (check_wifi) 2>/dev/null && fail "Wi-Fi passphrase accepted: ${psk@Q}"
done
printf '%064d\n' 0 >"$psk_file"
(check_wifi) || fail "a 64-digit key was refused"
rm -rf -- "$wifi"

# A user name that is already a group or account is refused before the disk
# is wiped: useradd would refuse it after pacstrap.
cfg=$(mktemp)
printf '%s\n' DISK=/dev/vda HOSTNAME=box USERNAME=video USER_PASSWORD_FILE=/x LUKS_PASSPHRASE_FILE=/x SUBARCHY_REPO=file:///r >"$cfg"
getent() { [[ $1 == group && $2 == video ]]; }
out=$( (read_config "$cfg") 2>&1) && fail "USERNAME=video was accepted"
[[ $out == *"video is a system account or group"* ]] || fail "user name message: $out"
unset -f getent
# docker and realtime are groups, and sddm, git and the others accounts,
# only on the installed system, so the live image's getent does not know them.
getent() { return 2; }
for name in docker realtime sddm git avahi rtkit polkitd tss cups cups-browsed nvidia-persistenced; do
  sed -i "s/^USERNAME=.*/USERNAME=$name/" "$cfg"
  out=$( (read_config "$cfg") 2>&1) && fail "USERNAME=$name was accepted"
  [[ $out == *"$name is a system account or group"* ]] || fail "user name message: $out"
done
unset -f getent
rm -f -- "$cfg"

# /etc/default/limine is not sourced: limine-entry-tool (ConfigReader.java,
# 1.40.0) takes everything after `=`, strips one pair of surrounding double
# quotes and keeps the quotes inside as they are. A quote, $ or backtick in
# KERNEL_CMDLINE_EXTRA reaches the kernel unchanged that way; shell quoting
# such as '...' would become part of the command line.
boot=$(mktemp -d)
target=$boot
mkdir -p "$target/boot"
unset -f subcult-hw
luks_uuid=1234
conf[KERNEL_CMDLINE_EXTRA]='acpi_osi="!Windows 2015" x=$HOME y=`id`'
write_boot_config >/dev/null 2>&1 || fail "write_boot_config failed"
got=$(sed -n 's/^KERNEL_CMDLINE\[default\]=//p' "$target/etc/default/limine")
[[ $got == \"*\" ]] || fail "limine command line is not in double quotes: $got"
got=${got#\"} got=${got%\"}
[[ $got == *' acpi_osi="!Windows 2015" x=$HOME y=`id`' && $got == "rd.luks.name=1234=root "* ]] ||
  fail "limine command line: $got"
[[ $(<"$target/etc/kernel/cmdline") == "$got" ]] || fail "the two command lines differ: $(<"$target/etc/kernel/cmdline")"
conf[KERNEL_CMDLINE_EXTRA]=""
rm -rf -- "$boot"

unset -f sed
# --help lists every config key.
help=$(bash "$root/install/subarchy-install" --help)
# shellcheck disable=SC2154 # keys is the installer's list of config keys
for key in ${keys}; do
  [[ $help == *"$key "* ]] || fail "--help does not mention $key"
done
[[ $help != *"set -euo"* ]] || fail "--help printed the script body"
echo "installer-check-test: ok"
