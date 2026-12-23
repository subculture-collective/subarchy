---
title: "Release notes 0.0.0"
type: review
status: draft
review: pending
created: 2026-11-20
updated: 2026-12-21
tags: [review, release, hardware]
aliases: [Release notes, 0.0.0 release notes]
---

# Release notes 0.0.0

Draft release notes for the first Subarchy release, version `0.0.0`
([[0066-versioning|ADR 0066]]). Written 2026-11-20 for issue #279, as a
draft the owner reads before #84 closes (checklist Q21 in
[[test-checklist]]). Updated 2026-11-28 with the owner's rulings of that
day ([[pending-decisions]]).

**This is a draft, not the release notes.** The release commit is not
chosen. Everything marked **FILL AT TAG** is empty on purpose and must be
filled from the tagged build, not from the candidate below. The hardware
lines are final only after the owner session (#275); until then each row
says what was recorded and what is still pending.

How to read the claims. Every statement names an issue comment, a CI run or
a repository document, with its date. Dates are UTC unless marked CST. A
comment that was moved from Gitea to GitHub on 2026-11-10 carries the date
it was first written. This note records what those sources say; it does not
add a result of its own.

## Release identity

| Field | Value |
|---|---|
| Version | `0.0.0` ([[0066-versioning\|ADR 0066]]) |
| Release commit | **FILL AT TAG:** full commit hash on `main` |
| Core package release | **FILL AT TAG:** `subarchy-0.0.0-<release>` (the release number is the commit count) |
| Arch snapshot on the stable channel | **FILL AT TAG:** `YYYY/MM/DD` |
| Verify run | **FILL AT TAG:** run id, attempt and result |
| Package run | **FILL AT TAG:** run id, attempt and result |
| ISO run | **FILL AT TAG:** run id, attempt, and live plus installed check counts |
| ISO size and SHA-256 | **FILL AT TAG:** bytes and hash of the release image |
| Hardware results taken on | **FILL AT TAG:** core release and kernel of the install the owner session used |
| Owner sign-off | **FILL AT TAG:** date and issue comment (#84) |

The full offline ISO, too large for a GitHub release file, is served from
object storage, with `SHA256SUMS` and its detached signature on the GitHub
release (#259, decided 2026-11-28; the release steps are #351). The
signature is made with the key in `subarchy-release.asc`, fingerprint
`A5B3 6401 CB08 2011 5C02 DA44 CE72 0056 3E13 ADA0` (#263). Download address: **FILL AT TAG**.

Licence ([[0053-licence|ADR 0053]], #261, ruled 2026-11-28): the gate
passes for the tag once the #283 notice matrix and a readback of the
notices from an installed system are done. The rulings it also needed are
made: `displaylink` and the NVIDIA 580xx packages stay in the public
registry on their vendors' terms, and the owner's statement on the SUBCULT
marks and artwork is on ADR 0053. Whether the two checks are done:
**FILL AT TAG**.

## Audience and support

Subarchy 0.0.0 is built for its owner first. The source is public and
there is no support promise (#265 a1, decided 2026-11-28); that is looked
at again once the release has run a month without a serious fault. While
the version is 0.x, a version number promises no compatibility, and
migrations carry an installed system forward (c1,
[[0066-versioning|ADR 0066]]). Report bugs as GitHub issues. Report
security problems privately, as `SECURITY.md` at the repository root
describes (d1 + d3).

## Last fully qualified build

The last build that passed the full set of checks is main `9e32591`, core
`0.0.0-638`, Arch snapshot `2026/11/15`. It is **not** the release
candidate: on 2026-11-20 the owner lifted the hold on merges, so main moves
past it and the release needs its own runs
([#84 comment, 2026-11-20 15:04](https://github.com/subculture-collective/subarchy/issues/84#issuecomment-7042864244)).
It is the build installed on the Linux workstation on 2026-11-16, so it is the build the
hardware results below were taken on.

What the 2026-11-16 receipt on #84 records for `9e32591`
([#84 comment, 2026-11-16 17:28](https://github.com/subculture-collective/subarchy/issues/84#issuecomment-6923894528)):

| Check | Result |
|---|---|
| Gitea run 23108, ISO job 44226, attempt 1 | Passed. Retained evidence shows 6 live plus 118 installed, 124 runtime checks |
| Gitea run 23109, packages | Publish job 44239, attempt 2, passed at 17:25:24. Stable and edge verified in a fresh container, then a normal online install of 255 packages that installed core `0.0.0-638` |
| Gitea run 23109, publish job 44228, attempt 1 | Failed: publication passed, then registry transfers for two packages reset at 17:07:46. Recorded as a transient transport failure; no origin or client cause was established |
| Gitea run 23110, source verify | Attempt 2 passed (verify 44232, package 44233, shell 44234) |
| ISO identity | 7,099,686,912 bytes, SHA-256 `4fc180fc1615a255f1e48bc4013c7a5acefabbe16dfb94b996fa45d5f4d1ff90`, from the source-bound capture receipt. The follow-up on 2026-11-16 did not rehash it |

The same comment says the CLI prints `subcult 0.0.0`; `638` is the package
release, not the CLI version.

## Tested hardware

One machine: a Dell XPS 15 9520 (the Linux workstation), BIOS 1.44.0, with an Intel
Iris Xe and an NVIDIA RTX 3050 Ti hybrid GPU pair
([#249, 2026-11-17](https://github.com/subculture-collective/subarchy/issues/249),
[#195, 2026-11-16 21:08](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6929383535)).
Subarchy is installed on the SPCC M.2 SSD, serial `AA231221NV01KG05237`;
Omarchy stays on a separate Crucial SSD
([#51, 2026-11-08](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6782833085)).

No other machine has run Subarchy. Nothing else is tested.

### Results on core `0.0.0-638`

Installed 2026-11-16 (owner report,
[#51, 20:11](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6927921652)).
Kernel `7.3.4-zen2-2-zen`, NVIDIA driver `620.70.06`, from the read-only
readback that evening
([#51, 20:38](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6928690350)).
The last column is
the pending owner session #275; its steps are from the runbook on
[#51, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-7033827474),
which that comment says had not been run. Since the hold was lifted, the
release candidate is a later build, and the Linux workstation needs it installed before
or at that session
([#84, 2026-11-20 15:04](https://github.com/subculture-collective/subarchy/issues/84#issuecomment-7042864244));
the rows below describe core 638 only.

| Row | Result recorded | Source | Owner session #275 |
|---|---|---|---|
| Boots from the SPCC disk | Passed. Installed system readback: root is btrfs `@` through the LUKS mapping on the SPCC disk | [#51, 2026-11-16 20:38](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6928690350) | Not repeated |
| Failed units after install | None, system or user | same | Pending, step 6.1 |
| Intel and NVIDIA OpenGL | Passed. Default context on Intel Iris Xe; explicitly offloaded context on the RTX 3050 Ti. Two context paths only, not every GPU mode | [#51, 2026-11-16 21:07](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6929359466) | Pending, steps 3.1 to 3.8 |
| NVIDIA mode switch | Not tested | same | Pending, steps 3.1, 3.2, 3.7 and 3.8 |
| NVIDIA runtime power on battery (P9) | **Failed** on Zen. See [[#Known limitations]] | [#195, 2026-11-17](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6936334494) | Pending, steps 1.5, 1.14 and 2.1 to 2.3 |
| Wi-Fi | Connected, zero RX and TX errors in a short sample. Reconnect after reboot not recorded | [#51, 2026-11-16 21:07](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6929359466) | Pending, step 1.16 timing only |
| Speakers | Passed. The owner heard two notes | same | Pending, step 1.10 |
| Microphone and headphones | Not tested | same | Pending, step 1.10 |
| Bluetooth | Not tested. The adapter is powered; no peripheral was paired | same | Pending, step 1.11 |
| Lid close, wake and unlock | Passed. Kernel log: `PM: suspend entry (s2idle)` at 01:58:37 and `suspend exit` at 01:58:48, about 11.8 s apart; the owner unlocked and the desktop returned. An earlier owner-reported cycle at 00:31 has no kernel markers | [#51, 2026-11-17 02:05](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6935670883), [00:33](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6933854721) | Pending, steps 1.12, 1.14 and 2.3 |
| Suspend from the power menu | Not tested | [#51, 2026-11-17 02:05](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6935670883) | Pending, step 1.16 |
| Battery profile switching | Not tested. UPower reports a wrong power source (#249) | [#51, 2026-11-17 02:40](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6936334862) | Pending, steps 1.7 and 1.8 |
| Graphical splash | Not observed | [#51, 2026-11-20 runbook](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-7033827474), [[first-install#Results on core 638]] | Pending, steps 1.4 and 4.8 |
| Secure Boot | Not tested on hardware. Disabled on this install | [#51, 2026-11-16 20:38](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6928690350) | Not in the session: deferred past the tag (#268 b1, 2026-11-28) |
| TPM unlock | Not tested on hardware. One TPM present, no LUKS token enrolled | [#51, 2026-11-16 21:07](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6929359466) | Not in the session: deferred past the tag (#268 b1, 2026-11-28) |
| DisplayLink dock | Not tested. No DisplayLink device was enumerated | same | Pending, steps 3.3 to 3.9 |
| Shell at scale 1.6 | Not tested. The panel ran at scale 2 | same | Pending, steps 3.1 and 3.2 |
| Retained Omarchy boots | Not observed on this install. A Crucial firmware entry is present | same | Pending, step 4.7 |
| Linux LTS boot | Not booted on this install. NVIDIA DKMS is installed for both kernels | same | Pending, steps 2.1 to 2.3 |
| Fingerprint reader | Not tested on this install | [[first-install#What the reinstall reset]] | Pending, steps 1.9 and 1.12 |
| Google calendar (#89) | Not tested. `gws` and the calendar config were absent on 2026-11-16 | [#268 brief, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/268#issuecomment-7034389631) | Pending, Part 5 |
| Two-monitor reconnect (#98, M4) | Not tested. The panels were not connected at the readback after the 2026-11-16 reinstall | same | Pending, step 3.5 |

The row names follow the acceptance list on #51. Rows marked pending may
turn into passes or failures after the session; the final column then
changes, and failures get their own issues linked from #51. Under the
owner's ruling of 2026-11-28 (#268 a1), #51 may close with rows the
session attempted but could not complete recorded as not tested; each such
row is listed here with a dated reason.

### Results on earlier installations

These were observed on earlier installs of Subarchy on the same laptop
(2026-11-09 and 2026-11-14 to 2026-11-16, before the 2026-11-16 reinstall).
They are history, not results for core `0.0.0-638`
([[first-install#What the reinstall reset]]).

| Row | Result | Source |
|---|---|---|
| NVIDIA runtime power on battery under linux-lts `6.18.63-3-lts` | Passed: `suspended`, "Enabled (fine-grained)", video memory off, suspended time rising. Same driver and settings fail under Zen | [#195, 2026-11-15 03:42](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6888705161) |
| HT3 headphones: three noise modes, HT3-only volume, battery percentage | Owner confirmed | [#51, 2026-11-15 03:46](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6888745945) |
| Lid close and unlock, then standalone `systemctl suspend`, after the suspend fixes (Gitea PR #229 at the time; the suspend issue is GitHub #101) | Passed on core 438 and core 448. The first-install note records the standalone suspend; the 2026-11-09 comment records the lid cycle | [#51, 2026-11-09 23:54](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6782833850), [[first-install#Standalone suspend, November 9 evening]] |
| Dock with three monitors and lid closed | Layout applied and read back from the live compositor. Physical undock, cable swaps and reopen were not observed | [#51, 2026-11-16 17:15](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6923587683) |

## Untested ports (ADR 0050)

[[0050-hardware-support|ADR 0050]] ports Omarchy's x86_64 hardware fixes
for every vendor and area in its table, and says each port stays marked
untested until it runs on the matching machine. The 2026-11-08 progress
note says none had run on real hardware beyond what the VM exercises.
Under the owner's ruling of 2026-11-28 (#271), the fixes ship as they are
for 0.0.0, and the notes carry a tested and untested table generated
from `internal/hw/fixes.go`. The code records no hardware evidence beyond
the Omarchy source path and a note on what is missing, so those fill the
last column; the sources cited below say what has run on hardware. Change a
fix's state in the code, then run `make hw-fix-table`; `make docs-check`
fails when the table is stale.

<!-- BEGIN GENERATED hw-fixes: `subcult hw fixes --all --markdown`; do not edit by hand -->
| Fix | What it does and where it applies | State | Source and note |
|---|---|---|---|
| `intel-wifi7-eht` | Turn Wi-Fi 7 (802.11be) off on Intel radios that fail with it | Untested | `install/hardware/intel/fix-wifi7-eht.sh` |
| `intel-fred` | Flexible Return and Event Delivery on Panther Lake (kernel command line fred=on) | Untested | `install/hardware/intel/fred.sh` |
| `intel-lpmd` | Intel Low Power Mode Daemon on the Intel laptops it supports | Untested | `install/hardware/intel/lpmd.sh`. Arrow Lake-U and H (models 181 and 197) and Wildcat Lake (213) are left out: intel-lpmd 0.1.0 in the pinned snapshot exits on them, and 0.1.1 is the first release with support |
| `intel-video` | Intel video acceleration: the oneVPL dispatcher and runtime beside the media driver | Untested | `install/hardware/intel/video-acceleration.sh` |
| `intel-ipu7-camera` | Intel IPU7 camera (OmniVision OV08F4 sensor) | Untested | `install/hardware/intel/ipu7-camera.sh`. intel-ipu7-camera is not in Arch's repositories; package it under packaging/aur before this fix can install it |
| `nvidia-modeset` | NVIDIA open driver: kernel modesetting and the modules in the initramfs | Untested | `install/hardware/nvidia.sh` |
| `nvidia-runtime-pm` | Hybrid NVIDIA laptops: fine-grained runtime power management, so the card powers off in Intel mode | Untested | `install/hardware/nvidia.sh`. on the Linux workstation with driver 620.70.06 on battery, checklist P9 passed on linux-lts 6.18.63 (2026-11-15) and failed on linux-zen 7.3.4 (2026-11-15 and 2026-11-17): the card stayed active with Runtime D3 status Not supported; boot the LTS entry until #195 is fixed |
| `asus-rog` | ASUS ROG laptops: asusctl and its daemon for fans, keyboard lights and profiles | Untested | `install/hardware/asus-rog.sh` |
| `asus-z13-touchpad` | ASUS ROG Flow Z13 (GZ302): the detachable keyboard's touchpad counts as internal | Untested | `install/hardware/asus/fix-z13-touchpad.sh` |
| `asus-expertbook-b9406` | ASUS ExpertBook B9406 (Panther Lake): panel replay off, touchpad pressure quirk | Untested | `install/hardware/asus/fix-asus-ptl-b9406-display.sh, fix-asus-ptl-b9406-touchpad.sh` |
| `asus-ptl-backlight` | ASUS Panther Lake laptops (ExpertBook B9406, Zenbook UX5406AA): backlight over DPCD | Untested | `install/hardware/asus/fix-asus-ptl-display-backlight.sh` |
| `asus-proart-p14-speakers` | ASUS ProArt P14 (H7407BA) speaker firmware | Untested | `install/hardware/asus/fix-asus-proart-p14-speakers.sh`. asus-proart-p14-speaker-firmware is not in Arch's repositories; package it under packaging/aur before this fix can install it |
| `framework16-qmk` | Framework Laptop 16: the input modules' QMK raw HID reachable by the logged-in user | Untested | `install/hardware/framework16.sh, framework/qmk-hid.sh`. qmk-hid, the tool that talks to the modules, is not in Arch's repositories; package it under packaging/aur |
| `lenovo-yoga-pro7-bass` | Lenovo Yoga Pro 7 14IAH10: the bass speakers through the ALC287 Yoga 9 pin layout | Untested | `install/hardware/lenovo/fix-yoga-pro7-bass-speakers.sh` |
| `dell-xps13-ptl-speakers` | Dell XPS 13 DX13260 (Panther Lake): the speaker amplifiers' firmware | Untested | `install/hardware/dell-xps13-ptl-speaker-firmware.sh`. the 10280e54 files are in linux-firmware-cirrus 20260910-1 and later. The kernel needs its own entry for these amplifiers: Linux 7.2 and later have it, and so does LTS from 6.18.53. linux-zen 7.3.4 and linux-lts 6.18.63 both qualify; an LTS before 6.18.53 does not |
| `dell-xps13-sidecar-amps` | Dell XPS 13 DX13260 with SKU 0E53: the sidecar amplifiers' firmware | Untested | `install/hardware/dell-xps13-sidecar-amps.sh`. The kernel needs its own entry for these amplifiers: Linux 7.2 and later have it, and so does LTS from 6.18.53. linux-zen 7.3.4 and linux-lts 6.18.63 both qualify; an LTS before 6.18.53 does not |
| `dell-xps-haptic-touchpad` | Dell XPS haptic touchpad driver | Untested | `install/hardware/dell-xps-touchpad-haptics.sh`. dell-xps-touchpad-haptics is not in Arch's repositories; package it under packaging/aur before this fix can install it |
| `tuxedo-keyboard` | TUXEDO and Slimbook laptops: keyboard backlight and hotkeys (nothing is installed) | Untested | `install/hardware/fix-tuxedo-backlight.sh`. the kernel's uniwill-laptop driver lists TUXEDO's Uniwill models; linux-zen 7.3.4 has it, linux-lts 6.18.63 does not. It does not cover Clevo models or name Slimbook. The TUXEDO drivers for those are in the AUR (tuxedo-drivers-dkms) and blacklist uniwill_laptop themselves |
| `apple-t2` | Macs with the T2 chip: the kernel, firmware and fan daemon of the t2linux project; boot modules and command line | Untested | `install/hardware/apple/fix-t2.sh`. linux-t2, apple-t2-audio-config, apple-bcm-firmware-fetcher and t2fanrd come from the t2linux repository, not Arch's; add that repository or package them first. The t2bce_vhci and hci_bcm4377 modules (boot and initramfs) belong to that kernel and are listed only once it is installed |
| `apple-brcmfmac-supplicant` | Macs with Broadcom Wi-Fi: the WPA handshake in software (brcmfmac feature_disable) | Untested | `install/hardware/apple/fix-brcmfmac-supplicant.sh` |
| `apple-spi-keyboard` | MacBooks with the SPI keyboard and trackpad (2015 to 2017): the applespi driver in the initramfs | Untested | `install/hardware/apple/fix-spi-keyboard.sh`. macbook12-spi-driver-dkms is not in Arch's repositories; package it under packaging/aur. Once it is, the initramfs needs MODULES+=(applespi intel_lpss_pci spi_pxa2xx_platform), spi_pxa2xx_pci instead of intel_lpss_pci on the MacBook8,1 |
| `apple-nvme-suspend` | MacBooks whose NVMe drive must stay out of D3cold for suspend to work | Untested | `install/hardware/apple/fix-suspend-nvme.sh` |
| `surface-firmware` | Microsoft Surface: the Marvell Wi-Fi firmware | Untested | `install/hardware/surface.sh` |
| `surface-keyboard` | Microsoft Surface: the aggregator and keyboard modules in the initramfs | Untested | `install/hardware/fix-surface-keyboard.sh`. the machine's pinctrl module is taken from the live system when it is loaded there; otherwise add it to the list by hand |
| `dell-power` | Dell firmware power and charging controls in the battery widget | Untested | `plugin: omarchy-dell-power-profiles 1.2.2 (behaviour only)`. the widget writes the firmware files as the user; the package's udev rule hands them to wheel |
| `broadcom-wl` | Broadcom BCM4360 and BCM4331 Wi-Fi through the wl driver (DKMS) | Untested | `install/hardware/fix-bcm43xx.sh` |
| `bluetooth-privacy` | Bluetooth LE controllers that forget their pairing, such as Xbox pads: BlueZ device privacy (nothing is changed) | Untested | `install/hardware/bluetooth-privacy.sh, bin/omarchy-apply-bluetooth-privacy (4.6.1)`. off unless you run `subcult setup bluetooth privacy on`, which refuses while any device is paired; `off` undoes it |
| `synaptics-intertouch` | Synaptics touchpads over RMI4 instead of PS/2 (psmouse synaptics_intertouch) | Untested | `install/hardware/fix-synaptic-touchpad.sh`. Omarchy enables intertouch for the running session only when psmouse is not loaded, so the kernel's allowlist decides; a persistent option would force it on pads the allowlist excludes. Try `modprobe -r psmouse && modprobe psmouse synaptics_intertouch=1`, and keep it in /etc/modprobe.d by hand if it helps |
| `elgato-camlink-4k` | Elgato Cam Link 4K as a loopback camera (v4l2loopback, exclusive caps) | Untested | `install/hardware/fix-elgato-camlink-4k.sh`. the relay that feeds the capture into the loopback device (v4l2-relayd and its unit) is not in Arch's repositories and is not ported yet |
| `hid-apple-fkeys` | Function keys first on Apple-style keyboards (hid_apple fnmode=2) | Tested | `install/hardware/fix-fkeys.sh` |

<!-- END GENERATED hw-fixes -->

The table gives each fix's state. The cited comments add two hardware
reads, from the Dell XPS 15 9520 above, the only machine that has run
Subarchy; no cited comment records which fixes `subcult hw fixes` lists on
it.

- `nvidia-runtime-pm`: its settings (`DynamicPowerManagement=2` and
  `power/control=auto`) were loaded on core 607 on 2026-11-15
  ([#195, 2026-11-15 01:55](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6887593155))
  and on core 638 on 2026-11-17
  ([#51, 2026-11-17 02:40](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6936334862)).
  Loaded is not the same as working: the card still does not suspend on Zen
  (see [[#Known limitations]]).
- `dell-power`: owner results from the first install on 2026-11-09. The
  profile changed but the Dell label stayed stale until interaction, and the
  Dell permission unit worked at boot with charging thresholds 50/85
  ([#51, 2026-11-09 06:49](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6782833250),
  [23:54](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6782833850)).
  Not repeated on core 638.

Outside the catalogue, ADR 0050's thermald, Vulkan and wireless
regulatory-domain items have no hardware result either.

ADR 0050 also lists fixes that are noted but not installed because their
packages are not in Arch's repositories (the IPU7 camera, qmk-hid, the Dell
haptic touchpad and TUXEDO drivers, `v4l2-relayd`); see its progress notes.
The aarch64 fixes are not ported at all.

## Checked only in a VM

Secure Boot, TPM unlock and snapshot restore have run only in the VM
install test, never on the Linux workstation.

- Secure Boot and TPM: the 2026-11-08 VM run passed 78 checks "including
  snapshots and emulated Secure Boot/TPM"
  ([#51, 2026-11-08](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6782833085));
  [[0012-secure-boot|ADR 0012]] and [[0010-disk-encryption|ADR 0010]] say
  the VM test enables them. On the Linux workstation, Secure Boot is disabled and the
  LUKS volume has no token
  ([#51, 2026-11-16 21:07](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6929359466)).
  Checklist Q1 says key custody and the PCR policy are to be decided before
  a hardware test ([[test-checklist]]). On 2026-11-28 the owner deferred
  Secure Boot and TPM unlock on hardware past the tag (#268 b1), so this
  release has them tested in the VM only, and Q1 is not answered first.
- Snapshot restore: `tools/iso/install-test.py` runs
  `limine-snapper-sync --restore` in the VM and checks the change made
  after the snapshot is gone (read in the repository on 2026-11-20, not
  rerun). Checklist R1, the same check on hardware, is unchecked, and the
  owner-session runbook says the restore is not run in the session
  ([#51, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-7033827474)).
  The runbook does boot a snapshot entry from Limine (step 4.6).
- The VM has no NVIDIA device, so none of the GPU results above come from
  it ([#195, 2026-11-16 15:13](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6920392864)).

## Known limitations

| Issue | What is wrong | Latest recorded state |
|---|---|---|
| #195 | On Zen `7.3.4-zen2-2-zen` with stock driver `620.70.06`, the NVIDIA card never reaches runtime D3 on battery: `runtime_status=active`, suspended time zero, "Runtime D3 status: Not supported". The awake card drew about 3.6 W in the 2026-11-14 report | Failed on battery on 2026-11-15 and again 2026-11-17 ([#195](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-6936334494)). LTS passed on an earlier install, 2026-11-15, and is the tested workaround; not repeated on core 638. A source candidate for the upstream fix (NVIDIA PR #1512) built and booted in a VM, was not installed on the Linux workstation, and matches the current upstream head ([#195, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/195#issuecomment-7033748537)). Whether #195 blocks the release is open (#285) |
| #249 | With every USB-C port empty and AC offline, the kernel's UCSI supply `USBC000:003` reads `online=1, Charging` and UPower reports `OnBattery=false`, so the power profile stays `balanced` | Seen 2026-11-17 02:28 on core 638. The 2026-11-20 diagnosis puts the fault at or below the kernel's UCSI connector state and proposes no code change; the cold-boot, post-suspend and reconnect controls have not been run ([#249, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/249#issuecomment-7033753978)). On 2026-11-15, on an earlier install, all three UCSI supplies read offline after unplugging |
| #286 (L7) | A black screen of about 11 s before the disk passphrase prompt | Measured from boot logs on the 2026-11-14 reinstall: about 1.7 s of the 2.73 s before the prompt is NVIDIA module loading in the initrd; the rest falls in the 10 s loader phase. The gap itself has not been timed with a stopwatch, and the cause is not settled ([[first-install#Reinstall on November 14]], [[test-checklist]] F2). Open, with no fix |
| #89 | Google calendar sync is implemented (PR #215) and unconfirmed with a real account | Not attempted as of 2026-11-20 ([#268 brief](https://github.com/subculture-collective/subarchy/issues/268#issuecomment-7034389631)). On 2026-11-28 the owner ruled it is attempted in the owner session and not required for the release (#268 c2) |
| #98 | The two-monitor reconnect test (M4) is outstanding. Both ONN panels report the same serial `0x01010101`, so a saved layout follows the connector, not the panel | Not tested on core 638: the panels were not connected at the readback after the 2026-11-16 reinstall ([#268 brief](https://github.com/subculture-collective/subarchy/issues/268#issuecomment-7034389631)). Earlier that day, on the previous install, both panels ran in a dock layout and reported the shared serial; undock, replug and cable swaps were not observed ([#51, 2026-11-16 17:15](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6923587683)). On 2026-11-28 the owner kept M4 as an attempt in the owner session and closed #98's extra-frames finding as not reproducible (#268 d1) |
| #345 | The stable channel takes every Arch package from one server, `archive.archlinux.org`. While it is unreachable, stable systems cannot install or update packages, live ISOs and fresh installs that use the snapshot are affected the same way, and the daily update check cannot refresh its count | Seen 2026-11-21: the archive reset connections from the Linux workstation, from the development host and from outside the homelab, and `subcult-update-check.service` failed ([#345](https://github.com/subculture-collective/subarchy/issues/345)). The owner accepted the risk for 0.0.0 on 2026-11-28 (option 3) |
| #269 | The live medium logs root in without a password on tty1 and on the serial console (`ttyS0`), so anyone at the keyboard or on a serial cable gets a root shell on the live system. The installed system does not do this | Kept for 0.0.0 by the owner on 2026-11-28 (#269 a1); the next image moves the serial console to a separate boot entry (a3). See [[0063-security-hardening\|ADR 0063]] |
| Q25 | Captive-portal sign-in, the exception in [[0020-dns\|ADR 0020]], is not built. DNS stays on strict DNS over TLS, so a portal's sign-in page is not expected to load | Not tried on a portal network (checklist N2). Not required for the first release: the owner's ruling of 2026-11-28 (#256, checklist Q25) |
| none | The installer removes the unsigned bootstrap package database, so `pacman` reports no `[subarchy]` database until the first sync fetches the signed one. `yay` and `tzupdate` are not in the default install | Observed 2026-11-16 ([#51, 20:38](https://github.com/subculture-collective/subarchy/issues/51#issuecomment-6928690350)); described there as consistent with the installer source, not as a defect |

The L6 ruling (#268) was made on 2026-11-28: Secure Boot and TPM unlock on
hardware are deferred past the tag (b1), Google calendar sync (#89) is
attempted but not required (c2), and #98's extra-frames finding closes as
not reproducible while M4 stays an attempt (d1). Rows the L5 ruling (#285)
defers: **FILL AT TAG.** Failures found in the owner session are added
here with their issue numbers.

## Added since the last qualified build

Built after `9e32591` and checked only in the VM install test, not on
the Linux workstation. Gitea run 25181 (main `eed881f`, core `0.0.0-723`, Arch snapshot
`2026/12/20`, 2026-12-21) passed all 131 install checks; stable has served
that build since the same day.

| Feature | What was checked | Issue |
|---|---|---|
| Printing | CUPS starts only when asked; a driverless network printer is found and prints a PDF without being added first (CUPS 2.4.21); CUPS listens on loopback only. Tested with CUPS's own test printer in the guest, not a physical or USB printer ([#294, 2026-12-21](https://github.com/subculture-collective/subarchy/issues/294)) | #294 |
| Full keymap and cheat sheet | 126 described bindings load in Hyprland, and Super+K lists them in the launcher ([#292, 2026-12-21](https://github.com/subculture-collective/subarchy/issues/292)). Not yet tried on the Linux workstation: checklist D37 | #292 |
| Factory reset | `sudo subcult system factory-reset`, with `--keep-home`. Both modes ran in the full offline VM install test on the development host at `71ce693` (2026-12-21, 138 checks): after each reset the system booted as installed with Secure Boot on, TPM unlock working and the kernel matching its modules, and `remove-old` deleted the old root and home. Full mode needs the `@home-factory` snapshot, which installs before 2026-12-21, the Linux workstation's included, lack. Not run on the Linux workstation (#262) | #262 |
| Offline manual | The site's documentation pages are installed under `/usr/share/doc/subarchy/manual` and open from the launcher's Subarchy Manual entry or `subcult help manual`; CI fails when the command tables differ from the commands' metadata ([[0067-user-manual\|ADR 0067]], #277). The package test checks the files and the VM install test checks that it opens; not tried on the Linux workstation | #277 |

## Not in the first release

Each of these is described by an accepted decision or the site, and none is
built at `9e32591`. This list states what was not found in the repository
on 2026-11-20. On 2026-11-28 the owner put the manual's offline copy
(#257) and printing (#294, checklist Q10) after the tag and kept same-disk
install deferred (#272); the other rows have no ruling on whether they
wait for a later release. Printing, the full keymap, factory reset and the
offline manual were built after that; see the section above.

| Missing | What the source says | Issue |
|---|---|---|
| Backups | ADR 0060 chose restic backups; nothing is built ([#276, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/276)) | #276 |
| Same-disk install | Deferred beyond the first release: the installer wipes the whole selected disk. Only whole-disk encrypted installs are supported ([[guided-installer-scope]], [#250 decisions, 2026-11-20](https://github.com/subculture-collective/subarchy/issues/250)) | PR #233 |

## Verification of this note

- `/usr/bin/python3 tools/obsidian/check-vault.py`: result recorded in the
  pull request for #279.
- Not checked: that the sources still say what they said on 2026-11-20, and
  every **FILL AT TAG** field. Nothing here was run on the Linux workstation.

Related: [[first-install]] · [[test-checklist]] · [[0050-hardware-support|ADR 0050]] · [[0066-versioning|ADR 0066]] · [[review-index|Review index]]
