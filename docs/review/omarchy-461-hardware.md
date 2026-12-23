---
title: "Omarchy 4.6.1 hardware assessment"
type: review
status: active
review: done
created: 2026-12-18
updated: 2026-12-18
tags: [review, hardware, omarchy]
---

# Omarchy 4.6.1 hardware assessment

On 2026-12-18 on the CI runner, I compared the [4.5.0 hardware tree](https://github.com/omacom/omarchy/tree/v4.5.0/install/hardware)
with [4.6.1](https://github.com/omacom/omarchy/tree/v4.6.1/install/hardware)
and Subarchy at `a96ba65`. Start with unnecessary driver restrictions and
service activation. There is no evidence here for replacing Zen or LTS.

## Changes worth making

These recommendations apply to `internal/hw/fixes.go`, package selection
in `internal/hw/hw.go` and the target setup in `install/subarchy-install`.
Each recommendation below has the disposition **adapt**. The path index
uses the same identifiers.

| Priority | Finding and proposed behavior | Upgrade and reversal | Check before shipping |
|---|---|---|---|
| H1 | The [TUXEDO removal](https://github.com/omacom/omarchy/commit/70d3e678eab41b0d3511bf5110d270cf413cf605) cites native Uniwill support. Subarchy blacklists Clevo WMI on all TUXEDO and Slimbook machines without supplying the replacement DKMS driver. Stop writing that blacklist by default. Native support on one family says little about the others. | Offer removal only for a byte-identical generated file with no replacement driver installed. Back it up and restore on regression, rebuilding affected boot images in both directions. | Test both vendors, unrelated DMI, edited files and installed third-party drivers. Check keyboard backlight and hotkeys with Zen and LTS on Clevo and Uniwill separately. |
| H2 | Omarchy skips thermald when ThinkPad DYTC lap mode is present. Subarchy selects the package for every Intel CPU and enables it by unit file presence. Add a service eligibility check for `/sys/devices/platform/thinkpad_acpi/dytc_lapmode` while keeping package selection. Record the exception under [[0021-power]]. | Skip automatic enablement on matching new installs. Report existing failures and offer to disable with prior state saved. Restore that state on reversal. | Exercise Intel with and without that sysfs file and AMD. Check unit status after boot and resume and confirm platform thermal management on a matching ThinkPad. |
| H3 | [Omarchy's Dell migration](https://github.com/omacom/omarchy/blob/v4.6.1/migrations/1795805414.sh) separates kernel support for SKU 0E53 from firmware support for 10280e54. Replace both unconditional packaging suggestions with checks or guidance for Linux 7.2+ across **all** kernels and Cirrus firmware 20260910-2+ respectively. Subarchy already selects Cirrus by amp detection. | Update catalogue text and regenerate release notes. No package removal. Revert text and table together. | Test mixed Zen/LTS, unknown versions, nine firmware aliases and absent amp. Confirm bass and channel output on DX13260 before marking tested. |
| H4 | Preserve explicit keyboard settings across modprobe files. `Apply` protects an unowned destination but the x86 rule can still add a competing `hid_apple` setting elsewhere. Keep function keys first on untouched machines. | Skip creation where a different file specifies fnmode. Offer to withdraw only an unchanged generated duplicate. Restore its saved bytes to undo. | Test comments, unrelated options, explicit media keys, repeated application and effective module options after reboot. |
| H5 | Evaluate BlueZ device privacy for new, unpaired systems to retain BLE Xbox controller bonds. Follow the [upstream helper](https://github.com/omacom/omarchy/blob/v4.6.1/bin/omarchy-apply-bluetooth-privacy) and respect explicit settings including off. | Leave paired systems alone. Offer opt-in elsewhere, save previous configuration and apply at next service start. Restore the prior value on reversal. | Check empty configuration, existing bonds, explicit off and two runs. Pair, reboot and reconnect a BLE controller and headset before changing defaults. |
| H6 | Add Intel laptop CPU models 181, 197 and 213 to the LPMD list after confirming the shipped daemon supports them. Defer model 170 XML overrides and the wake boost hook until power or resume measurements justify each. | Use normal installer package and service selection. Offer existing laptops the same selection only if the service was never explicitly disabled. Restore prior enablement and package state to undo. | Test each ID with and without a battery, model 172 and non-Intel controls. Compare idle draw, service logs and wake latency before and after. |

The [Arch snapshot](https://archive.archlinux.org/repos/2026/11/15/) pinned
in `default/pacman/snapshot` has linux-zen 7.3.4.zen2-2, linux-lts 6.18.63-3
and linux-firmware-cirrus 20261019-1. For H3 the firmware clears the version
floor, while LTS falls below the kernel floor. Keep the LTS caveat unless
a backport is confirmed. The archive also has intel-lpmd 0.1.0-4. Its presence
alone does not establish support for the three extra models in H6.

For every change run `go test ./internal/hw`, `make hw-fix-table`,
`python3 tools/test/hw-fix-table-test.py` and installer tests. The existing
Go hardware suite and release table check passed on the CI runner. No physical
devices, firmware contents or VM boots were tested in this review.
Keep the untested labels required by [[0050-hardware-support]] until the
relevant hardware checks pass.

## Path index

Each path is relative to `install/hardware/`. A means added, M modified
and D deleted. The 92 paths below comprise 54 additions, 33 modifications
and five deletions. Outcomes refer to this release's change, including
cases where Subarchy only documents the underlying driver.

### Adapt · H1–H6

In order, the paths map to H1, H2, H3 twice, H4, H5 and H6.

- D `fix-tuxedo-backlight.sh`
- M `intel/thermald.sh`
- D `dell-xps13-ptl-speaker-firmware.sh`
- D `dell-xps13-sidecar-amps.sh`
- M `fix-fkeys.sh`
- A `bluetooth-privacy.sh`
- M `intel/lpmd.sh`

### Already covered · detection and boot options

The [PCI helper](https://github.com/omacom/omarchy/blob/v4.6.1/bin/omarchy-hw-pci) reads sysfs vendor and device IDs. Subarchy already matches the Broadcom lists and Intel 8086:e440 and 8086:272b, setting disable_11be=Y. The ASUS panel and backlight switches and Panther Lake fred=on survive the upstream boot helper rewrite unchanged.

- M `apple/fix-brcmfmac-supplicant.sh`
- M `fix-bcm43xx.sh`
- M `intel/fix-wifi7-eht.sh`
- M `asus/fix-asus-ptl-b9406-display.sh`
- M `asus/fix-asus-ptl-display-backlight.sh`
- M `intel/fred.sh`

### Already covered · installation mechanics

The Go package and service lists already batch selection. The installer writes the regulatory domain directly and uses NetworkManager. No legacy archinstall cleanup is needed. Package queuing adds no new driver support for the noted Dell and QMK packages or speaker plugins.

- M `all.sh`
- M `asus-rog.sh`
- M `dell-xps-touchpad-haptics.sh`
- M `framework16.sh`
- M `intel/sof-firmware.sh`
- M `network.sh`
- M `set-wireless-regdom.sh`
- M `speaker-tuning.sh`
- M `surface.sh`

### Already covered · SPI guidance

The Apple SPI note already specifies additive MODULES+=. The external driver remains unavailable through the base selection.

- M `apple/fix-spi-keyboard.sh`

### Decline · distribution-specific packages

Cam Link, IPU7 and Xbox prebuilt modules target linux-omarchy. Keep the existing DKMS or documented camera gaps under [[0004-kernel]]. The removed DGX setup and unsigned T2 repository were never prerequisites here.

- M `fix-elgato-camlink-4k.sh`
- M `intel/ipu7-camera.sh`
- D `nvidia-apps.sh`
- D `pacman.sh`
- A `xbox-controllers.sh`

### Defer · NVIDIA laptop extras

Retain dual-kernel DKMS and current hybrid power management under [[0006-gpu-drivers]]. Revisit powerd on a laptop exposing NVDA0820 and the container toolkit on a requested GPU workload. Check power use and GPU access before enabling either.

- M `nvidia.sh`

### Defer · Intel legacy graphics

Subarchy checks the display class but selects modern media and Vulkan packages for all Intel displays. Revisit if supporting older GPUs. Check VA-API and Vulkan on both sides of the generation cutoff and distinguish gma500 from xe on shared IDs.

- M `intel/video-acceleration.sh`
- M `vulkan.sh`

### Defer · connectivity

Require a missing ath12k board entry and a trusted source for its calibration data, a reproduced MT7925 shutdown failure, or measured AX211 battery savings respectively. Check the existing NetworkManager policy before adding a per-radio exception.

- A `fix-ath12k-board-data.sh`
- A `fix-mt7925-bluetooth.sh`
- A `intel/fix-ax211-wifi-powersave.sh`

### Defer · Intel Macs

Revisit FaceTime HD with a distributable driver and user-supplied firmware path. The GPU ordering workaround, optional T2 module and fan threshold need a supported T2 kernel and boot, thermal and panel tests on the relevant Mac.

- A `apple/fix-facetimehd.sh`
- A `apple/fix-mbp16-1-gpu-order.sh`
- M `apple/fix-t2.sh`

### Defer · ZBook Ultra G3a

Require a matching Ryzen laptop and reproduced display or wake failure. Test each setting separately. Review the DMA isolation implications of IOMMU passthrough before considering the sleep change.

- A `hp/fix-hp-zbook-ultra-g3a-display.sh`
- A `hp/fix-hp-zbook-ultra-g3a-sleep.sh`

### Defer · workload tuning and accessories

Require a measured need for AMD monitoring tools, higher integrated GPU memory limits, low-RAM tuning or Razer lighting. Benchmark memory pressure with the existing [[0014-swap-hibernation]] setup before adopting settings designed around an AI workload.

- A `amd/rocm.sh`
- A `gpu-memory.sh`
- A `low-memory.sh`
- A `razer.sh`

### Decline · other architectures

Snapdragon, NVIDIA N1x and GB10, and Raspberry Pi boot, firmware, memory, camera, audio and power changes fall outside [[0003-cpu-architectures]]. The existing P14 note concerns N1x and should stay outside x86 support claims.

- A `acer/fix-acer-aspire-16-ai-boot.sh`
- A `acer/fix-acer-aspire-16-ai-speakers.sh`
- A `anduril/fix-anduril-bluechip-boot.sh`
- A `anduril/fix-anduril-bluechip-camera.sh`
- M `asus/fix-asus-proart-p14-speakers.sh`
- A `asus/fix-asus-proart-p16-speakers.sh`
- A `asus/fix-asus-proart-pz13-speakers.sh`
- A `asus/fix-asus-vivobook-s15-boot.sh`
- A `asus/fix-asus-vivobook-s16-boot.sh`
- A `asus/fix-asus-zenbook-14-ux3480qa-audio.sh`
- A `asus/fix-asus-zenbook-14-ux3480qa-boot.sh`
- A `asus/fix-asus-zenbook-14-ux3480qa-power.sh`
- A `asus/fix-asus-zenbook-a14-boot.sh`
- A `asus/fix-asus-zenbook-a16-boot.sh`
- A `asus/fix-asus-zenbook-a16-camera.sh`
- A `asus/fix-asus-zenbook-a16-firmware.sh`
- A `asus/fix-asus-zenbook-a16-nvme.sh`
- A `asus/fix-asus-zenbook-a16-speakers.sh`
- A `asus/fix-asus-zenbook-a16-wifi.sh`
- A `asus/vivobook-s14.sh`
- A `gb10/memory-watermark.sh`
- A `gb10/nvidia-memory-pools.sh`
- A `hp/fix-hp-omnibook-3-16-ct0-boot.sh`
- A `hp/fix-hp-omnibook-3-speakers.sh`
- A `hp/fix-hp-omnibook-5-sleep.sh`
- A `hp/fix-hp-omnibook-ultra-14-speakers.sh`
- A `hp/fix-hp-omnibook-x14-boot.sh`
- A `lenovo/fix-lenovo-ideacentre-mini-boot.sh`
- A `lenovo/ideapad-slim-5x.sh`
- M `lenovo/yoga-slim7x.sh`
- A `microsoft/fix-surface-pro-11-boot.sh`
- A `microsoft/surface-laptop-7.sh`
- A `microsoft/surface-laptop8.sh`
- A `microsoft/surface-pro-11.sh`
- M `n1x.sh`
- M `nvidia/dgx-spark-boot.sh`
- M `qualcomm/dtb-uki.sh`
- M `qualcomm/firmware.sh`
- A `qualcomm/glymur-display.sh`
- A `qualcomm/hamoa-display.sh`
- A `qualcomm/hibernation-drivers.sh`
- A `qualcomm/hibernation.sh`
- M `qualcomm/initramfs.sh`
- M `qualcomm/kernel-params.sh`
- A `qualcomm/oem-firmware.sh`
- A `qualcomm/powerprofiles-floor.sh`
- A `qualcomm/reboot-watchdog.sh`
- A `raspberrypi/raspberry-pi-4.sh`
- A `samsung/galaxy-book4-edge-14.sh`

Related: [[omarchy-4-6-1-review]] · [[0050-hardware-support]] · [[release-notes-0.0.0]]
