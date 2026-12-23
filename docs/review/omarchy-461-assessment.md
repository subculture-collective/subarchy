---
title: "Omarchy 4.6.1 catch-up assessment"
type: review
status: active
review: done
created: 2026-12-18
updated: 2026-12-18
tags: [review, omarchy]
---

# Omarchy 4.6.1 catch-up assessment

Keep Subarchy's boot stack, desktop and package sources. Prioritize failures
that can strand an installation or mislead someone about recovery. For new
workflows, start with a reversible display layout preview and an explicit
way to launch an agent against a model the owner already runs. Neither
requires importing the Omarchy shell or running a new daemon.

This one-time assessment fulfills [[omarchy-4-6-1-review]]. Decisions below
were recommendations at review time. The owner subsequently approved
[[0071-omarchy-reviews]] and the [[roadmap#Omarchy 4.6.1 follow-up|expanded roadmap]]
(#370), including an optional dock and opt-in inference hosting. Those
choices supersede the deferrals in this assessment and its desktop note.
On 2026-12-18 on the CI runner, the comparison used Subarchy `a96ba65` and the
[4.5.0 to 4.6.1 range](https://github.com/omacom/omarchy/compare/v4.5.0...v4.6.1).
Evidence comes from source, package metadata and host tests. No live
installation, firmware enrollment, desktop trial or hardware qualification
took place.

## Proposed order

| Order | Work and acceptance | Dependencies |
|---|---|---|
| 1 | Make firmware trust reporting truthful and catch unavailable installation inputs before partitioning. Exercise signed recovery across a kernel change and test package trust failures. | [[omarchy-461-security]] and the installer checks below. Use disposable guests. Coordinate with #329 and #291. |
| 2 | Correct printing coverage, warn on battery drain under AC and address the Clevo blacklist and ThinkPad service selection. Correct the Dell release table before publishing it. | [[omarchy-461-hardware]] H1–H3, [[omarchy-461-desktop]], #279 and hardware acceptance #51. Keep NVIDIA power qualification in #195 and #285. |
| 3 | Record build inputs, verify two builds, then qualify large captures and the H4–H6 keyboard, Bluetooth and power changes on matching systems. | Reuse #278 and #364 for release provenance. Check both kernel families. |
| 4 | Trial display preview and per-launch model selection independently. Leave the dock, hosting, gaming expansion and replacement apps outside the release path. | Owner choice of first agent and endpoint for a trial. Keep command skill generation under #324 and package installation under #319. |

The three linked assessments contain the per-change tests, migration and
reversal steps. No new decision is needed to correct inaccurate status or
test existing contracts. Changing login, bootloader, app defaults, agent
account ownership or architecture would reopen the cited ADRs.

## Installer and images

**Adapt preflight.** In `install/subarchy-install`, `check_sources` runs
before `partition`. The full image passes on repository presence. The net
image probes a byte of core.db and, for remote sources, subarchy.db.
An unavailable extra database, missing package or damaged offline payload
can still surface in `pacstrap_packages` after the disk is wiped. This is
a source-level failure path. Omarchy's [RC2 installer](https://github.com/omacom/omarchy/releases/tag/v4.6.0-rc2)
checks an image payload. Subarchy installs packages individually.

Resolve the actual base, desktop, CLI and hardware package set against the
selected sources before partitioning. Verify available offline payloads
against their package metadata. Report the source and missing or invalid
input. A successful online check cannot guarantee subsequent downloads.
Test missing extra, stale local repository, truncated package, invalid
signature, offline full and healthy net in `tools/test/installer-check-test.sh`
and `tools/iso/install-test.py`. Compare a sentinel disk hash before and
after every rejected attempt. Keep the existing fallback for a valid full
image. Installer-only change, no installed migration. Revert the image
build if a valid install is rejected.

**Already covered** for encrypted installs, UEFI, setting the keyboard
before unlock and applying hardware files before kernel image generation.
See `write_boot_config`, `encrypt` and [ISO 429](https://github.com/omacom/omarchy-iso/pull/429).
Confirm a generated blacklist inside both UKIs in the recovery test.
**Decline** prebuilt root images, parallel image writers, systemd-boot
baking and first-boot rekey changes. Subarchy formats the final Btrfs
filesystem and installs into it. There is no throwaway image format step.
[ISO 702](https://github.com/omacom/omarchy-iso/pull/702), 701, 695 and
719 address that other path. **Defer** a live desktop and its removable
drive policy ([703](https://github.com/omacom/omarchy-iso/pull/703)) until
a try-before-install workflow is requested. Keep the installer environment
small. Defer locale catalogue tooling (707) until translation scope changes.

**Adapt build provenance first.** The profile uses the epoch for labels,
but `tools/iso/build.sh` invokes sudo mkarchiso without pinning it.
The script exports the kernel and a sorted package list, while
`tools/ci/build-iso.sh` records SHA-256. These checks establish different
facts from independent rebuilds. Follow [ISO 712](https://github.com/omacom/omarchy-iso/pull/712)
and compare 690, 692, 700 and 711 for timestamps, cache ordering and
filesystem differences. Do not copy Btrfs root-image machinery.

- Derive a UTC epoch from the source commit and pass it through both
  privilege boundaries. Record revision, edition, epoch, builder image and
  tools, snapshot, repository database and package hashes alongside each
  full and net artifact. Require the package list to exist. Keep release
  checksums and signing intact.
- Build each edition twice on clean workers with identical recorded inputs.
  Compare the unsigned ISO hashes, then inspect the first differing layer
  if they differ. Check boot and encrypted installation for both. Only
  advertise reproducibility after equal hashes. No installed migration.
  Revert metadata production and publishing together if incompatible.

## Packages and performance

**Adapt printing.** [[0022-printing]] promises socket-activated CUPS and
driverless discovery. `install/packages/desktop.txt` names
`system-config-printer`. The installer enables Avahi, with no explicit
CUPS socket or browsing service. Following named hard dependencies of the
three install lists through the [pinned core and extra databases](https://archive.archlinux.org/repos/2026/11/15/)
found Ghostscript but neither cups nor cups-browsed. The settings app
depends on libcups. This check excludes virtual providers, local recipes
and runtime state. Adding Ghostscript alone would miss the service gap.

Declare the printing packages and socket explicitly. Check the discovery
service against local-only policy and the idle budget. Test the offline
package closure, a cold socket start, discovery, single and multi-copy PDF
jobs on a test IPP printer and no unintended listening interfaces. Check
both fresh and upgrade paths. Offer setup on existing systems, respecting
masked units. Save and restore prior unit states without deleting queues.

**Defer graphics workarounds until reproduction on a pinned build.**
The archive selected by `default/pacman/snapshot` supplies the following
versions. The versions below come from archive metadata. Installed versions may differ.

| Release reference | Subarchy assessment |
|---|---|
| [NVIDIA 4350](https://github.com/omacom/omarchy-pkgs/pull/4350) | The reported flip stall starts at 620.73.04. The snapshot has nvidia-open-dkms 620.70.06-1. Test DPMS, hotplug and resume per output on the next affected snapshot before carrying a patch. |
| [Chromium 5248](https://github.com/omacom/omarchy-pkgs/pull/5248) and [5237](https://github.com/omacom/omarchy-pkgs/pull/5237) | Arch Chromium 157.0.8103.38-1 predates the reported 159 video path. The Canvas crash involved an Omarchy patch for 158. Decline that patch series. Check 8/10-bit playback and Canvas readback on NVIDIA Wayland with a clean profile at upgrade. |
| [Older AMD workaround](https://github.com/omacom/omarchy/blob/v4.6.1/default/uwsm/default) | Mesa 26.2.7-1 predates the cited 26.3 combination. Test Chromium and Electron on amdgpu and a control before disabling modifiers. Do not set a global override. |
| [Kernel 5228](https://github.com/omacom/omarchy-pkgs/pull/5228), [Cua 5089](https://github.com/omacom/omarchy-pkgs/issues/5089), 4882 and 3980 | Decline linux-omarchy 7.3.6-17, Cua plugin rebuilds, Omarchy Neovim binary permissions and legacy NVIDIA package metadata. The corresponding recipes are absent from Subarchy. |

**Defer performance defaults.** Subarchy already mounts with noatime and
zstd level 3 and allocates half of RAM to zram. Omarchy changes compression,
reclaim, GPU budgets, session protection, browser residency and startup.
Keep existing settings until an 8 GiB guest and a representative laptop
show a repeatable bottleneck. Compare boot and shutdown time, wakeups,
session RSS, interactive latency under pressure, OOM victims, battery and
disk use one change at a time. Use `tools/iso/idle-budget.json`. Retain
explicit user settings. Real-time audio and JACK are **already covered**
by rtkit and pipewire-jack in the desktop list. Defer additional codecs,
SoundWire and filter-specific detection until a failing device is available.

## Release coverage

The complete Git trees match the extracted tags by change count, including
file modes and symlinks. There are 1,237 additions, 3,157 modifications and
434 deletions. Of these, 2,104 are manual changes. The migration subset has
217 additions, 13 edits and three removals. Group migrations by their final
effect. For example the Dell removal changes the catalogue advice, while
browser relaunch, launcher replacements and agent dispatcher moves target
state Subarchy never created. **Decline** importing migration scripts,
Omarchy documentation, icons, artwork, CI and test harnesses. Use the
behavior checks above in Subarchy's existing suites. The review groups the effects of 1,509 commits by behavior.

The index below numbers bullets from one within each linked release
section, excluding download links and checksums. [RC1](https://github.com/omacom/omarchy/releases/tag/v4.6.0-rc1)
highlights map to the same numbers in [RC2](https://github.com/omacom/omarchy/releases/tag/v4.6.0-rc2).
Add 27 to RC1 feature numbers and 19 to RC1 fix numbers. The eight RC2
summary bullets revisit boot, desktop, performance, hardware, gaming,
security, installer and fixes respectively. The table groups each item by
its primary review. See [4.6.1](https://github.com/omacom/omarchy/releases/tag/v4.6.1)
for the last two columns.

| Review | RC2 highlights | RC2 features | RC2 fixes | Improvements | Fixes |
|---|---|---|---|---|---|
| [[omarchy-461-security]] | — | 1, 7–8, 28, 53–54, 60–61 | 1, 12, 17, 19–20, 22, 30, 35–36 | — | 7–8, 11, 16–23 |
| [[omarchy-461-hardware]] | 15 | 18–20, 64, 71–74 | 10, 13–14, 23, 27 | 4–5 | 6, 14–15, 30–42 |
| [[omarchy-461-desktop]] | 1–13 | 2–6, 9–16, 21–24, 26, 29–33, 35–49, 52, 55–59, 62–63, 65–70 | 3–9, 11, 15–16, 18, 24–25, 28–29, 31–34, 37–39, 41–42, 45–56 | 7–12 | 24–29 |
| Installer, distribution and performance above | 14, 16–18 | 17, 25, 27, 34, 50–51 | 2, 21, 26, 40, 43–44 | 1–3, 6 | 1–5, 9–10, 12–13 |

The [4.6.0 announcement](https://omarchy.org/news/2026/12/omarchy-4-6/)
also groups changes by workflow. Local models and generated media map to
the endpoint and hosting decisions. Tiling, icons, themes, panels, apps,
browser, gaming, hotkeys and additional features map to the desktop review.
Login, UEFI and authentication map to security. Installation speed, China
editions and system tuning map to the installer and package decisions.
Spark, Snapdragon, Apple Silicon and hardware sections map to the hardware
index. Decline architecture-specific packages and images, including
[Apple resume](https://github.com/omacom/omarchy-mac-pkgs/pull/258),
ARM firmware, Broadcom packaging, Pi and Radxa under [[0003-cpu-architectures]].
Check package and ISO changes against the referenced pull requests. Exact
binary contents of the published Omarchy images were not independently
attested.

Additional dispositions for the announcement and release candidates follow.

- **Adapt** the regression checks for config refresh, plugin loading and
  launcher paths from [10413](https://github.com/omacom/omarchy/pull/10413).
  Keep packaged widgets under [[0068-shell-plugin-api-v0]] and distinguish
  user-managed dotfile links in `internal/atomicfile` from privileged
  writes in `internal/systheme`. Exercise both contracts in temporary
  directories, including cancellation and retained user settings. Tests
  only, no migration. Remove individual fixtures to reverse.
- **Defer** Intel installer flicker, external-power lid behavior, display
  glitches, GTK renderer changes, recording hangs, lock wake behavior,
  update interruption and inaccessible devices until reproduced on the
  corresponding Subarchy path. Check display hotplug, encrypted unlock,
  resume and cancelled updates on a disposable install. Do not change
  system-wide rendering or suspend settings on this evidence.
- **Defer** diagnostics beyond `subcult hw` until a missing check is
  identified during #51. Decline importing first-login prompts, regional
  editions, reset menu placement and combined disk and login password
  changes. Subarchy already offers separate encrypted disk and user
  credentials. Keep existing credentials and bindings through upgrades.

## Checks and remaining decisions

On the CI runner, `make verify` passed with the installed Neovim binary ahead of
the mise shim. The shim failed when the theme test isolated HOME. The
suite skipped checks requiring Hyprland, Lua, rsvg-convert and missing
fonts. A separate comparison matched the path and status of every hardware
entry to the two Git trees and checked that all 202 numbered entries in
the table occur exactly once.

The display editor precedes agent work in the preferred sequence. Choose
a workload and machine before selecting the optional runtime.

Related: [[omarchy-4-6-1-review]] · [[omarchy-461-security]] · [[omarchy-461-hardware]] · [[omarchy-461-desktop]] · [[roadmap]]
