---
title: "ADR 0050: Hardware support policy"
type: decision
status: accepted
adr: 50
created: 2026-11-06
updated: 2026-12-19
tags: [decision, adr, delivery, hardware]
aliases: [ADR 0050, R3, Hardware support]
---

# ADR 0050: Hardware support policy

Decision map item R3. Accepted 2026-11-06.

## Decision

**Port all of Omarchy's x86_64 hardware fixes** from the start, applied by
detection at install and re-checked by a hardware command afterwards.
Fixes for aarch64 machines are not ported
([[0003-cpu-architectures|ADR 0003]]).

## Scope from Omarchy 4.5 `install/hardware/`

| Vendor or area | Fixes |
|---|---|
| Apple (Intel, T2) | `fix-t2`, `fix-spi-keyboard`, `fix-suspend-nvme`, `fix-brcmfmac-supplicant` |
| ASUS | ROG (`asus-rog.sh`), ProArt P14 speakers, ExpertBook B9406 display, touchpad and backlight, Z13 touchpad |
| Dell | XPS 13 PTL speaker firmware, XPS 13 sidecar amps, XPS touchpad haptics |
| Framework | Framework 16, QMK HID |
| Intel | Wi-Fi 7 EHT, FRED, IPU7 camera, LPMD, SOF firmware, thermald, video acceleration |
| Lenovo | Yoga Pro 7 bass speakers |
| Microsoft | Surface, Surface keyboard |
| Tuxedo | Keyboard backlight |
| Peripherals | Elgato Cam Link 4K, Motorcomm YT6801 Ethernet, Broadcom BCM43xx, Synaptics touchpad, function keys |
| General | Bluetooth, network, NVIDIA, Vulkan, speaker tuning, wireless regulatory domain |

Not ported: `nvidia/dgx-spark-boot.sh`, `gb10/`, `n1x.sh`, `qualcomm/`, and
the Lenovo Yoga Slim 7x scripts, which target aarch64 machines. Check each
remaining script's target before porting; a few may also be aarch64-only.

Omarchy's 42 `omarchy hw` detection and matching commands (`hw match`,
`hw laptop`, `hw hybrid gpu`, `hw vm` and others) are the detection layer to
port with them.

## Options considered

| Option | Why not chosen |
|---|---|
| Tested tier with best-effort ports | Narrower; the owner wants broad support from the start. |
| Owner's machines only | Not a public distribution. |

## Consequences

- Most of these fixes cannot be tested without the hardware. Each port is
  marked **untested** until someone runs it on the machine; release notes
  list the tested set.
- Each fix keeps a link to its Omarchy source and version so later Omarchy
  fixes can be compared.
- Vendor add-ons such as Dell power profiles
  ([[0021-power|ADR 0021]]) follow the same detection.

## Progress

- 2026-11-07: `subcult hw` answers the matching questions the fixes ask
  (issue #66): `subcult hw <question>` exits 0 for yes, `hw match <text>`
  matches the product name or family, `hw matches` lists every answer, all
  from sysfs, `/proc` and udev data under a root directory, so fixtures
  stand in for machines in the tests. The questions follow Omarchy 4.5.0's
  `omarchy-hw-*` commands as behaviour and name their source; `hw vm` reads
  DMI and the CPU's hypervisor flag instead of `systemd-detect-virt`,
  `hw hybrid-gpu` does not ask supergfxctl, `hw touchpad` and
  `hw touchscreen` read input names and udev tags instead of `hyprctl`, and
  `hw laptop-closed` reads the ACPI lid only. Not ported: `intel-ptl` (lspci
  text; needs PCI ids) and so `dell-xps-oled`, the `aarch64` board
  variants beyond Apple, and the platform `displays.conf` lists.
- 2026-11-08: the Intel and general fixes (issue #81). `internal/hw/fixes.go`
  is the catalogue: each fix names its Omarchy 4.5.0 source, whether it has
  run on real hardware (none yet beyond what the VM exercises), the packages
  and services it adds (which `hw packages` and `hw services` carry) and
  the files it writes (modprobe options, initramfs modules, kernel command
  line drop-ins). `subcult hw fixes` lists the machine's, `--all` the
  catalogue, `subcult hw apply` writes the files, and the installer runs it
  on the target before pacstrap so the UKIs carry them. Ported: Wi-Fi 7
  EHT off on the two Intel radios that need it, FRED on Panther Lake,
  intel-lpmd on the Intel laptops Omarchy lists, Intel video acceleration
  (libvpl, vpl-gpu-rt beside the media driver), NVIDIA modeset and initramfs
  modules, the Apple function-key row for every x86 keyboard, and the
  wireless regulatory domain from the time zone (in the installer). The
  IPU7 camera fix is listed with a note: `intel-ipu7-camera` is not in
  Arch's repositories and needs packaging first. Bluetooth and
  NetworkManager were already enabled; thermald and SOF firmware were
  already chosen. Fixtures cover a Panther Lake laptop, an NVIDIA desktop
  and the VM.
- 2026-11-08: Apple and Surface (issue #105): Macs with the T2 chip get
  the boot modules, the initramfs modules and the kernel command line the
  t2linux kernel needs, and a note that the kernel, firmware and fan daemon
  come from t2linux's repository, not Arch's; Intel Macs with Broadcom Wi-Fi
  run the WPA handshake in software; the 2015 to 2017 MacBooks with the SPI
  keyboard are noted (the driver package needs vendoring; the module list
  goes in once it is there) and, where the NVMe drive breaks suspend, get a
  unit that keeps it out of D3cold. The T2 kernel's own modules are noted
  too, not listed, until that kernel is installed. Surface machines get the
  Marvell firmware and the aggregator and keyboard modules in the
  initramfs, with the pinctrl module read from the live medium's loaded
  modules when one is loaded there.
- 2026-11-08: the Dell power add-on (issue #91): the `dell-power` fix writes
  the machine layer of the bar config that enables the widget on a machine
  whose firmware registers the dell-pc platform profile (a new fact, from
  `/sys/class/platform-profile`); the fix catalogue accepts a plugin as a
  source, and a JSON file counts as the fixes' own when its first line
  carries the header in a `"#"` key.
- 2026-11-08: the vendor fixes (issue #82): ASUS ROG (asusctl and asusd),
  the ROG Flow Z13 touchpad rule, the ExpertBook B9406 panel-replay and
  touchpad quirk, the DPCD backlight on the Panther Lake ASUS models, the
  Framework 16 QMK HID rule, the Yoga Pro 7 bass speakers, and the Clevo WMI
  blacklist on TUXEDO and Slimbook machines. Listed with notes, not
  installed, because their packages are not in Arch's repositories: the
  ProArt P14 speaker firmware, qmk-hid, the Dell XPS 13 DX13260 speaker
  firmware and sidecar amplifiers, the Dell XPS haptic touchpad driver and
  the TUXEDO drivers. The facts gain the DMI product SKU for the Dell match.
- 2026-11-08: the peripheral fixes (issue #106): the Broadcom wl driver for
  BCM4360 and BCM4331, the Synaptics intertouch step as a note (Omarchy
  enables it for the running session only when the kernel's allowlist
  agrees, which the installer cannot judge), and the Elgato Cam Link 4K as a v4l2loopback camera with
  exclusive caps; the relay that feeds it (v4l2-relayd) is not in Arch's
  repositories and is noted, not installed. The Motorcomm YT6801 script is
  empty in Omarchy 4.5.0, so there is nothing to port.
- 2026-11-07: DisplayLink (issue #107): `evdi-dkms` and `displaylink` are
  vendored under `packaging/aur/`; with a `17e9` USB adapter present,
  `subcult hw packages` adds them (and the kernel headers DKMS needs),
  `subcult hw services` lists `displaylink`, and the installer enables it.
  The DKMS check after an update already covers evdi, being generic.
- 2026-11-28: how untested fixes ship (#271). Subarchy is owner first
  ([[0066-versioning|ADR 0066]], #265), so for 0.0.0 the fixes stay as
  they are: applied by detection, with no notice at install (a1). The
  release notes carry a table of tested and untested fixes. A visible
  label at install and first login, with a way to turn a fix off (a2),
  comes later. The table is generated from the catalogue in
  `internal/hw/fixes.go` (b1). Whether to get a second test machine is
  decided after the first release (c3).
- 2026-12-19: the Clevo WMI blacklist is gone (#386). It only stopped the
  out-of-tree `clevo_xsm_wmi` module, which neither kernel in the pinned
  snapshot has, to make way for TUXEDO drivers that Subarchy never
  installed. `tuxedo-keyboard` stays in the catalogue as a note. A migration
  offers to set an unchanged file aside on a machine without those drivers.
  Untested on TUXEDO, Slimbook or any other Clevo or Uniwill hardware.
- 2026-12-19: Dell XPS 13 DX13260 audio (#388). Arch carries what the two
  Omarchy packages worked around, so neither needs packaging. The firmware is
  in `linux-firmware-cirrus` from 20260910-1. The kernel entries for SKUs
  0E53 and 0E54 are in Linux 7.2 and, as a backport, in LTS from 6.18.53, so
  both kernels in the pinned snapshot have them. Both fixes now select the
  firmware package, because amplifier detection looks for ACPI CSC3551 and
  misses these SoundWire amplifiers. A migration installs it on an existing
  DX13260. Untested on a DX13260.
- 2026-12-19: `hid-apple-fkeys` respects an `fnmode` set elsewhere (#389).
  modprobe reads its files in name order and the last value wins, so
  `hid_apple.conf` used to override a choice made in, say, `apple.conf`.
  `subcult hw apply` now writes no file when another modprobe file sets
  `fnmode`. On an existing install with both, a migration offers to set
  Subarchy's unchanged file aside and rebuild the boot images. The default
  stays function keys first; Omarchy 4.6.1 moved to media keys first.
  Yielding is untested on a physical keyboard.
- 2026-12-19: `bluetooth-privacy` (#390) is listed on machines with a
  Bluetooth adapter and changes nothing by itself. It points to the opt-in
  command described in [[0018-bluetooth|ADR 0018]]. Untested on hardware.
- 2026-12-19: `intel-lpmd` stays off on CPU models 181 and 197 (Arrow Lake-U
  and H) and 213 (Wildcat Lake), which Omarchy 4.6.1 added (#391). The pinned
  snapshot (2026-11-15) has intel-lpmd 0.1.0-4. Its source and its binary
  list nine models, the same nine Subarchy selects, and the daemon exits on
  any other. 0.1.1, released 2026-12-09, is the first with the three. Add
  them when the snapshot carries it, after measuring idle draw and wake
  latency on such a laptop. Every configuration file in 0.1.0-4 also sets
  low power mode to off for all three power profiles, so check whether the
  service saves anything on the models already selected. None was tested.

Related: [[decision-map|Decision map]] · [[0005-firmware|ADR 0005]] · [[0006-gpu-drivers|ADR 0006]] · [[0049-installer|ADR 0049]]
