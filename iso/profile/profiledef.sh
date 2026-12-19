#!/usr/bin/env bash
# shellcheck disable=SC2034

iso_name="subarchy"
iso_label="SUBARCHY_$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y%m)"
iso_publisher="SUBCULT <https://subcult.tv>"
iso_application="Subarchy install medium"
iso_version="$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y.%m.%d)"
install_dir="subarchy"
bootmodes=('uefi.systemd-boot')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'xz' '-Xbcj' 'x86,arm64' '-b' '1M' '-Xdict-size' '1M')
bootstrap_tarball_compression=('zstd' '-c' '-T0' '--auto-threads=logical' '--long' '-19')
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/root"]="0:0:750"
  ["/root/.automated_script.sh"]="0:0:755"
  ["/root/.gnupg"]="0:0:700"
  ["/usr/local/bin/choose-mirror"]="0:0:755"
  ["/usr/local/bin/livecd-sound"]="0:0:755"
  ["/usr/local/lib/subarchy-install/subarchy-install"]="0:0:755"
)

# mkarchiso sources this file, so its call to xorriso comes here. The files it
# staged for the ISO still have the build's times, and xorriso copies them
# (#381). The staging directory is the last argument.
xorriso() {
  find "${!#}" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
  command xorriso "$@"
}
