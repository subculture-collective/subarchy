---
title: "ADR 0026: Update model and migrations"
type: decision
status: accepted
adr: 26
created: 2026-11-06
updated: 2026-12-21
tags: [decision, adr, packages, updates]
aliases: [ADR 0026, P3, Update model, Channels]
---

# ADR 0026: Update model and migrations

Decision map item P3. Accepted 2026-11-06.

## Decision

Two channels:

| Channel | Arch packages come from | For |
|---|---|---|
| **stable** (default) | A tested snapshot of Arch, advanced after CI installs, boots and checks it | Everyone |
| **edge** (opt-in) | Arch mirrors directly | Testers and the owner |

Subarchy's own repository ([[0025-package-repository|ADR 0025]]) follows the
same channel split.

One **update command** does, in order:

1. Take a snapper snapshot ([[0011-snapshots|ADR 0011]]).
2. Upgrade all packages.
3. Check DKMS modules built for both kernels; if not, say so and keep the
   previous kernel bootable.
4. Run pending **migrations**: timestamped scripts that change user or system
   configuration between Subarchy versions, each run once.
5. Update firmware through fwupd, AUR packages through yay, and mise tools.
6. Offer to remove orphaned packages and prune the package cache
   (`paccache`, from `pacman-contrib`).
7. Report what changed, which services need a restart, and whether a reboot
   is needed.

A daily **update check** (systemd timer) shows an indicator in the bar when
updates are available; nothing installs on its own. Added 2026-11-07,
borrowed from `omarchy update` (`firmware`, `aur pkgs`, `mise`,
`orphan pkgs`, `pkg prune`, `restart`) and `omarchy-update-user-notify`.

## Options considered

| Option | Why not chosen |
|---|---|
| Direct rolling only | Every Arch breakage reaches users the day it lands. |
| Staged only | Leaves testers without an early channel. |

## Borrowed from Omarchy

- The channel design: `default/pacman/mirrorlist-stable`, `mirrorlist-rc`,
  `mirrorlist-edge` and `omarchy channel set`. On 2026-11-06 Omarchy's stable
  mirror served a `core.db` dated 2026-10-22, while Arch's mirror had
  2026-11-05: about two weeks of staging.
- `omarchy-update` and `omarchy migrate`: snapshot first, then upgrade, then
  migrations named by Unix timestamp.
- The pacman hooks that guard updates (`00-omarchy-update-guard.hook`) and
  pause compositor reloads during a transaction.

## How the stable snapshot is served

Decided 2026-11-08 by the owner: the **Arch Linux Archive date pin**. Stable
points `core`, `extra` and `multilib` at
`https://archive.archlinux.org/repos/YYYY/MM/DD/$repo/os/$arch`; the date
is `default/pacman/snapshot`, shipped in the `subarchy` package and advanced
by a commit once CI has installed and booted that day. `subcult channel set
stable|edge` writes `/etc/pacman.d/subcult-mirrorlist` (the archive line, or
an include of Arch's mirrorlist for edge) and `/etc/pacman.d/subcult-repo`
(the Subarchy repository's server for that channel), and `subcult update`
refreshes the stable mirrorlist from the shipped date before upgrading. The
other option, an own mirror as Omarchy runs, needs storage and bandwidth on
the main server for the same result. The Archive documents this use (a dated
`Server` line) and serves every day's state; it is one host, so an outage
delays stable updates rather than breaking them.

## Consequences

- Stable users run Arch packages about two weeks old. Security fixes may need
  a way to move the snapshot early.
- CI must test a full install and boot per snapshot advance; that test is the
  gate for stable.
- Direct `pacman -Syu` bypasses the snapshot and migrations; the update guard
  should warn.

## Progress

- 2026-11-07: `subcult update` (`cmd/subcult-update`, `internal/update`)
  does steps 1 to 7 above: snapper snapshot, `pacman -Syu`, the DKMS check
  for every installed kernel, per-user migrations from
  `/usr/share/subcult/migrations` (markers in
  `~/.local/state/subcult/migrations`), fwupd/yay/mise when installed,
  orphan removal on confirmation, `paccache -rk2`, and a report of the
  snapshot, DKMS problems and whether a reboot is needed. `--dry-run` prints
  what would change. `subcult update check` counts updates with
  `checkupdates`. The VM install test runs it on a fresh install. Not yet:
  the channels, the daily check timer and bar indicator, and service restart
  detection.
- 2026-11-08: the channels (issue #69): `subcult channel`, `subcult channel
  set stable|edge` (`cmd/subcult-channel`, `internal/channel`), the
  installer puts new systems on stable, and `subcult update` refreshes the
  stable mirrorlist from the shipped snapshot date. The Subarchy repository
  server per channel is written to `/etc/pacman.d/subcult-repo`, which
  `pacman.conf` includes once packages are published there (#67).
- 2026-11-07, later: the daily check is a user timer
  (`subcult-update-check.timer`, enabled for every user by the package) that
  writes the count to `~/.local/state/subcult/update-count` for the bar to
  read. The root steps run through `subcult-update privileged`, which sudo
  allows without a password (ADR 0062). The bar indicator, channels and
  restart detection remain.
- 2026-11-13: the bar's updates widget (`shell/widgets/updates/`) shows
  the count, and `subcult update` reports which services need a restart
  (`internal/update/restart.go`, C5 #88). Update authentication now
  follows [[0069-update-authentication|ADR 0069]]: `subcult update`
  authenticates through sudo once at the start, and the passwordless sudo
  rule is gone. The stable snapshot advances weekly through
  `tools/ci/advance-snapshot.sh`, after the ISO build and VM install test
  pass against the new date ([[package-publishing]]).
- 2026-11-13: only the snapshot and package steps stop `subcult update`.
  A failed DKMS query is a warning. After a failed migration the reload,
  restarts and indicator refresh still run and the report is printed,
  since the packages are already replaced; the command then exits 1. An
  interrupt during the DKMS check or the migrations stops the run there.
  fwupd's "nothing to do" (exit 2) is not reported as a failure, and
  `--yes` passes fwupd `--assume-yes --no-reboot-check`; the report then
  says that staged firmware updates apply at the next reboot.
- 2026-11-20: the line under Consequences that stable users run Arch packages
  "about two weeks old" is out of date. The snapshot timer advances stable
  weekly, after the ISO build and VM install test pass on the new date
  (`docs/package-publishing.md`). Separately, what stable follows after the
  first tag is undecided (#260, [[pending-decisions]]). The timer is disabled
  until the tag (#258).
- 2026-11-20, later: `subcult update` refreshes the stable mirrorlist again
  after the upgrade. Before, the update that installed a `subarchy`
  package with a new snapshot date left core and extra at the old date,
  while Subarchy's own packages, built on the new date, were already
  installed; Arch's side moved only on the next update. Now `subcult-channel
  refresh --exit-changed` exits 3 when it moves the date, and the same run
  upgrades again. Checked by `internal/update` tests only; not yet run on
  an installed system across a real snapshot advance.
- 2026-11-20, later: `subcult channel set` also enables `[multilib]`, which
  the stock `pacman.conf` leaves commented out, and points it at the
  channel's mirrorlist with core and extra, as the section above says. A
  migration sets the current channel again on earlier installs. See
  [[0006-gpu-drivers|ADR 0006]].
- 2026-11-28: the daily check retries a failed `checkupdates` fetch
  (exit 1) twice, after 5 s and 15 s, and logs each failed attempt to the
  journal (#343). If every attempt fails, `subcult update check --state`
  keeps the last count, writes `~/.local/state/subcult/update-stale`
  (time of the first failure and reason) and exits 3, which the unit
  accepts; the next good check removes the marker. Checks that keep failing
  for three days exit 1, so the unit shows as failed. The bar does not read
  the marker yet. The refresh after `subcult update` tries once, since a
  person is waiting.
- 2026-11-28: the live ISO's own root is built from the snapshot too.
  `iso/profile/pacman.conf` named Arch's current mirror, so the live
  system booted a newer kernel than the installed one (7.3.5-zen1-1 against
  the snapshot's 7.3.4.zen2-2, seen 2026-11-21). `tools/iso/build.sh` now
  points core and extra at the snapshot archive for the live root and the
  offline download alike, and records the snapshot's linux-zen version
  beside the image; the boot test fails if `uname -r` differs (#344).
- 2026-11-28: the owner decided what stable follows after the first tag
  (#260). Stable lags edge (a3): it receives an edge build only after that
  build has passed the install test and sat on edge for an interval, and
  the promotion runs with the weekly snapshot advance. A build reaches
  stable only if the ISO build and the install test passed on that exact
  commit (b1). Edge keeps every main commit (c1). Arch security fixes
  reach stable with the weekly advance; an early advance for advisories
  stays #291 (d). Today every main commit is published to both channels,
  so this needs a publishing change; that is #350, which also brings
  [[package-publishing]] up to date.
- 2026-11-28: the stable channel takes every Arch package from one server,
  `archive.archlinux.org`. On 2026-11-21 it reset every connection, from
  inside and outside the homelab, and stable machines could not update
  (#345). The owner accepted that risk for 0.0.0 (option 3): it is a known
  limit in [[release-notes-0.0.0]], and no second snapshot source or own
  mirror is added for now.
- 2026-11-28, later: a requirement named only in an install list still reaches
  earlier installs through a migration. The owner chose a CI check over a
  desktop metapackage whose `depends=` would follow the install lists
  (#339, option 1; options 2 and 3 not adopted).
  `tools/ci/check-package-coverage.py`, run by `make docs-check`, fails
  when a package a shipped file calls is in no install list and not in the
  `subarchy` package's `depends=`, and when a newly called command has no
  entry in `tools/ci/package-commands.toml`. It finds the weather widget's
  linecast call; inetutils, usbutils, inotify-tools and rtkit, which no
  shipped file calls, are listed there as required. It also found
  xdg-utils and fontconfig in no list; every install already had them as
  dependencies, so `desktop.txt` names them and no migration was needed.
  See `install/README.md`.
- 2026-11-28, later: main publishes to edge only, and stable receives a
  build by promotion (#350, [[package-publishing#Promotion to stable]]).
  `.gitea/workflows/promote.yml` promotes the newest main commit whose
  `iso-net` job passed (b1) and whose build has been on edge for at least
  six days, if it is newer than stable's build. It copies exactly that
  commit's package files from edge, after checking edge's signatures, and
  checks stable afterwards. The weekly snapshot run starts it. Six days
  rather than seven, so that the build published with last week's advance
  qualifies despite the timer's random delay and the hours CI takes. The
  owner can promote a named tag or commit at once; its test must still have
  passed. Between promotions a stable system sees nothing new: it keeps the
  last promoted set, `subcult update` finds nothing from Subarchy, and the
  Arch snapshot date stays the one that set's core ships. The CI jobs that
  took packages from stable now take them from edge or from the commit's
  own build; the installer still puts new systems on stable. The line under
  Consequences that stable users run Arch packages "about two weeks old"
  should read: the snapshot advances weekly, and each new date reaches
  stable with the next week's promotion, so stable's Arch packages are 8 to
  15 days old. Not yet run on Gitea.
- 2026-12-19: the root upgrade step checks pacman's keyring before it starts
  pacman (#380, `internal/update/keyring.go`). It waits up to five minutes
  for a running `archlinux-keyring-wkd-sync` and 30 seconds for a GnuPG
  lock, then stops and names the holder. It also stops on a stray
  `pubring.kbx` that hides the trusted keys, and prints the commands that
  rebuild the keyring. It deletes nothing and leaves the timer and
  `SigLevel` alone; pacman still rejects a bad signature itself. A sync
  that starts after the check is not caught. Evidence is in
  [[omarchy-461-security]].
- 2026-12-21: the owner approved moving the stable snapshot from
  2026/11/15 to 2026/12/20 before the first tag, which replaces the hold
  decided on #258 for the snapshot. Reasons: CUPS 2.4.21 (direct printing
  to a found printer, and its security fixes) and five weeks of Arch
  security updates. A trial install on 2026/12/20 passed 130 checks on
  the development host on 2026-12-21. The weekly timer stays off; the build is promoted to
  stable by hand once its main install test passes.

Related: [[decision-map|Decision map]] · [[0025-package-repository|ADR 0025]] · [[0011-snapshots|ADR 0011]]
