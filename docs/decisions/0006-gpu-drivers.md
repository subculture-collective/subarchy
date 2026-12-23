---
title: "ADR 0006: GPU drivers"
type: decision
status: accepted
adr: 6
created: 2026-11-06
updated: 2026-11-20
tags: [decision, adr, foundation, gpu]
aliases: [ADR 0006, F5, GPU drivers]
---

# ADR 0006: GPU drivers

Decision map item F5. Accepted 2026-11-06.

## Decision

- **Intel and AMD**: Mesa with Vulkan (`vulkan-intel`, `vulkan-radeon`) and
  VA-API video decode (`intel-media-driver` on Intel), installed by detection.
- **NVIDIA, RTX 20-series and newer**: `nvidia-open-dkms` with `nvidia-utils`
  and `libva-nvidia-driver`.
- **NVIDIA, GTX 900 and 10-series**: `nvidia-580xx-dkms` with
  `nvidia-580xx-utils`, chosen by detection. Arch does not carry this branch;
  Omarchy rebuilds it in its repository, so Subarchy must too (P1).
- **Hybrid laptops**: the integrated GPU draws the desktop by default (Intel
  mode below). The NVIDIA GPU powers off when idle (runtime D3, fine-grained)
  and runs apps on request:
  - a per-app launcher (from `~/.local/bin/gpu-run` on the Linux workstation) that sets
    PRIME render offload variables;
  - a session-wide toggle (from `~/.local/bin/gpu-mode`) that writes the same
    variables into the compositor environment for newly launched apps.
- **32-bit graphics libraries** (`lib32-mesa`, `lib32-vulkan-*`,
  `lib32-nvidia-utils`) install **on demand**, when Steam, Wine or Lutris is
  installed. The `multilib` repository stays enabled. The full Intel, AMD and
  NVIDIA set is about 58 packages and 990 MB.

  Revised 2026-11-06 under [[0054-lightweight-battery-first|ADR 0054]]; the
  owner had first chosen to install them on every machine.

## Hybrid laptops: GPU modes (revised 2026-11-07)

Two modes for the whole session. Hyprland chooses its rendering GPU when the
session starts, so changing mode takes a logout and login.

| Mode | Default when | Hyprland renders on | Apps render on | NVIDIA |
|---|---|---|---|---|
| **Intel** | Always, unless the user chose NVIDIA | Intel only (`AQ_DRM_DEVICES` lists the Intel card) | Intel: Mesa EGL (`__EGL_VENDOR_LIBRARY_FILENAMES` set to Mesa's `50_mesa.json`) and Intel Vulkan (`VK_DRIVER_FILES`); `gpu-run` offloads one app to NVIDIA | Powered off (runtime D3) unless an app is offloaded |
| **NVIDIA** | Only after the user accepts the prompt | NVIDIA first, Intel second (Intel still owns the display outputs) | NVIDIA | On |

**Switching is never automatic.** When the laptop is on AC with two or more
external monitors (DisplayLink counts) and the session is in Intel mode, a
notification asks: "Switch the desktop to NVIDIA? Takes effect after you log
out", with Log out now, Later and Not on this dock. When undocked or on
battery in NVIDIA mode, a notification offers the switch back the same way.

At login, an accepted NVIDIA choice applies only if the machine is still on
AC with two or more external monitors; otherwise the session starts in Intel
mode ([[0054-lightweight-battery-first|ADR 0054]]). This login fallback was
proposed by the agent and confirmed by the owner on 2026-11-07.

Implementation notes:

- Device paths for `AQ_DRM_DEVICES` come from udev symlinks (for example
  `/dev/dri/subcult-igpu`, `/dev/dri/subcult-dgpu`), because the stable
  `/dev/dri/by-path/pci-…` names contain colons, which `AQ_DRM_DEVICES` uses
  as its separator, and `cardN` numbers can change between boots.
- The mode is chosen by a session environment generator before Hyprland
  starts ([[0031-session-manager|ADR 0031]]), not in shell startup files.
- Omarchy's `default/hypr/nvidia.lua` (`NVD_BACKEND`, `LIBVA_DRIVER_NAME`,
  `__GLX_VENDOR_LIBRARY_NAME` by GSP and display role) applies in NVIDIA mode.

### Evidence from the Linux workstation (2026-11-07)

- Every display connector (`eDP-1`, `DP-1` to `DP-4`, `HDMI-A-1`) belongs
  to the Intel GPU (`card2`, `i915`). The NVIDIA GPU (`card1`) has none; it
  can only render for others.
- Undocked, with only the laptop panel on, the NVIDIA GPU was **awake**:
  runtime status `active`, P8, about **3.6 W**. `Hyprland`, `quickshell` and
  `voxtype-osd-gtk` held `/dev/nvidia*` open.
- Causes: no `AQ_DRM_DEVICES`, so Hyprland opens every GPU; and glvnd tries
  NVIDIA's EGL first (`10_nvidia.json` sorts before `50_mesa.json`), so EGL
  apps open the NVIDIA device even when they draw on Intel.
- Intel mode is meant to fix this. Not yet verified: that NVIDIA reaches D3
  in Intel mode, and that NVIDIA mode drives the Intel outputs smoothly
  (Hyprland multi-GPU copy). Both need a test session on the Linux workstation.

## Options considered

| Option | Why not chosen |
|---|---|
| Open NVIDIA modules only | Leaves GTX 900/10-series owners on nouveau. |
| Nouveau and NVK only | No CUDA or NVENC, much worse laptop power use. |
| NVIDIA renders everything on hybrid laptops | Keeps the discrete GPU powered: shorter battery life, more heat. |
| iGPU only on hybrid laptops | The NVIDIA GPU is unusable until changed. |
| Apps switch to NVIDIA automatically when docked | The owner preferred moving the whole desktop. |
| Switch modes automatically on dock and power changes | The owner wants to be asked. |
| 32-bit libraries on every install | First choice; reversed for ADR 0054 because it adds about 1 GB to every machine. |

## Borrowed

- Omarchy 4.5 `install/hardware/nvidia.sh`: detection of the GPU generation
  and the open versus 580xx package choice.
- Owner scripts on the Linux workstation: `gpu-run`, `gpu-mode`. Their Hyprland-specific
  toggle file (`~/.local/state/omarchy/toggles/hypr/gpu-everything.conf`)
  changes with the compositor decision (L4).

## Consequences

- DKMS builds both NVIDIA modules for `linux-zen` and `linux-lts` on each
  kernel update ([[0004-kernel|ADR 0004]]). A failed build must block the
  update or keep the previous kernel bootable (P3, B5).
- Runtime D3 is on by default with the open driver on the Linux workstation's Ampere GPU
  (`Runtime D3 status: Enabled (fine-grained)`); the only NVIDIA module option
  set there is `nvidia_drm modeset=1`. Older GPUs may need
  `NVreg_DynamicPowerManagement`; check per generation when implementing.
- The `nvidia-580xx` branch has a finite support life; R3 must say what
  happens when NVIDIA drops it.

## Progress

- 2026-11-07: detection installs `vulkan-intel` and `intel-media-driver`
  for Intel graphics, `vulkan-radeon` for AMD, and for NVIDIA from device ID
  `0x1e00` (Turing) up `nvidia-open-dkms`, `nvidia-utils`,
  `libva-nvidia-driver` and both kernels' headers. Maxwell and Pascal cards
  get a note and nouveau until the 580xx branch is packaged. `subcult hw
  info` reports hybrid machines.
- 2026-11-07, later: GPU modes. A udev rule names the DRM device nodes
  `/dev/dri/subcult-igpu` and `/dev/dri/subcult-dgpu` (checked against
  the Linux workstation's `card2` Intel and `card1` NVIDIA). uwsm sources
  `/usr/share/uwsm/env-hyprland.d/50-subarchy-gpu` before Hyprland starts,
  which runs `subcult-gpu-env`: Intel mode pins `AQ_DRM_DEVICES`, Mesa EGL
  and the Intel Vulkan driver; NVIDIA mode applies only if chosen with
  `subcult gpu mode nvidia` and the machine is on AC with two or more
  external monitors (DisplayLink counts), otherwise the session starts in
  Intel mode. `subcult gpu run` offloads one app and drops the Intel pins
  for it. `tools/test/gpu-test.sh` covers the cases; on real hybrid hardware
  this is untested. The dock prompt waits for the shell's notifications.
- 2026-11-14: on the reinstalled Linux workstation (driver 620.70.06, linux-zen
  7.3.4) the card stayed `runtime_status=active` with `Runtime D3 status:
  Disabled by default` under the default `NVreg_DynamicPowerManagement=3`,
  so the Consequences note above no longer holds for that driver (#195).
  The `nvidia-runtime-pm` hardware fix, for hybrid NVIDIA laptops, sets
  `0x02` and NVIDIA's udev rules for `power/control=auto`. Untested on the
  hardware: P9 decides.

- 2026-11-14, evening: the owner booted the installed LTS kernel on
  the Linux workstation, closed btop and unplugged charger and powered dock. Passive
  readings on November 15 at 03:36–03:37 UTC confirmed `6.18.63-3-lts`,
  the same open NVIDIA driver `620.70.06`, `DynamicPowerManagement=2`,
  `power/control=auto`, battery discharging and the Intel-only
  `AQ_DRM_DEVICES`. Three samples ten seconds apart showed
  `runtime_status=suspended`, increasing suspended time, fine-grained RTD3
  enabled and video memory off. The earlier Zen `7.3.4-zen2-2-zen` battery
  test with that driver and setting stayed active with zero suspended time
  and RTD3 unsupported. LTS therefore passes P9 on this install; Zen still
  fails and #195 stays open. This matches the symptoms in
  [NVIDIA issue #1507](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1507)
  and its still-open [fix #1512](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1512),
  but that source fix has not been tested on the Linux workstation. Use the installed
  LTS boot entry as the tested workaround; no driver patch or boot-default
  change was made. See [[first-install]] for the dated comparison.

- 2026-11-20, from the comments on #195 and #51, nothing retested: the
  RTD3 result is unchanged. After the owner reinstalled Linux workstation on
  2026-11-16 (core `0.0.0-638`), a battery test on 2026-11-17 at 02:28 UTC
  with every USB-C port empty failed again on Zen `7.3.4-zen2-2-zen`: four
  passive samples showed `runtime_status=active`, suspended time zero and
  `Runtime D3 status: Not supported`, with the stock driver `620.70.06`,
  `DynamicPowerManagement=2` and `power/control=auto`. The LTS pass of
  2026-11-15 was on the earlier installation and has not been repeated on
  this one. So the `nvidia-runtime-pm` fix is applied and tested: it is
  enough on LTS and not enough on Zen 7.3. In the same samples UPower
  reported external power while on battery (#249); no common cause is
  established. A context-only backport of upstream #1512 was built for
  both kernels on 2026-11-16 and booted in a VM without an NVIDIA device;
  it has not been installed on the Linux workstation. #1512 has a newer head since
  2026-11-17; a comparison recorded on #195 on 2026-11-20 found it makes
  the same change as the candidate's patch, and no NVIDIA release carries
  it. Details: [[nvidia-rtd3-source-qualification]]. #195 stays
  open; LTS remains the tested workaround.

- 2026-11-20, later: "The `multilib` repository stays enabled" was not
  true on installed systems. The installed `pacman.conf` is the stock one,
  with `[multilib]` commented out, so `subcult app install steam` could not
  find `steam`. `subcult channel set` now enables `[multilib]` and points it
  at the channel's mirrorlist, like core and extra; the installer already
  runs it, and migration `1795206595` runs it again on earlier installs and
  syncs the new database. Checked by `internal/channel` tests and
  `tools/test/migration-multilib-test.sh`; the VM install test checks it on
  the next main run. Installing Steam on an installed system is untested.

Related: [[decision-map|Decision map]] · [[0004-kernel|ADR 0004]] · [[0005-firmware|ADR 0005]]
