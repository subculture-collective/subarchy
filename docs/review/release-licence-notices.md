---
title: "Release licence notice audit"
type: review
status: active
review: pending
created: 2026-11-16
updated: 2026-12-21
tags: [review, release, legal]
---

# Release licence notice audit

Observed on the development host, 2026-11-16, against main
`702f9e0ac9a75e5fc57a5f71a566c954003ffb94`. This advances the existing
licence criterion in #84 under #230; it does not record release approval.
#241 tracks the focused notice repair.

## Checked package bytes

All 24 recipes (core plus 23 others) were inventoried. Their 27 non-debug
outputs were read from the qualified stable database: each downloaded or
retained archive matched its signed database SHA-256, detached signature,
package name and version. The archive inventory records notice paths and
hashes. No application was rebuilt or run locally for this audit.

Core `0.0.0-634` carries its GPL text, the retained Omarchy and rice notices,
and Departure Mono's OFL text. Its 16 Go executables were inspected with
`go version -m`; their three external modules match `go.mod`.
The core archive lacks the linked TOML and Go/BSD notices. This change
retains the pinned texts in `LICENSES/` and installs them with core.
The provenance table records their versions and hashes.

`tzupdate 3.1.0-1` carries no licence text. Its checksum-pinned source
archive contains Christopher Down's MIT notice. Release `3.1.0-2` installs
that unmodified file. Focused regressions invoke both real package functions
using build-output fixtures, inspect archives, and reject changed or
unreadable notices. The regular core archive test also compares the added
texts byte for byte. These local checks establish staging behavior; they
are not newly built signed-package evidence.

Pult's `0.4.1.r2.g7a703f1-1` archive carries its GPL, MIT and HuJSON BSD
texts. Both NVIDIA 580xx 32-bit packages carry independent vendor licence
files; the 64-bit OpenCL output has only a licence-directory link to
`nvidia-utils`, without a dependency that supplies it. This change replaces
that link with an independent vendor notice and bumps the 64-bit recipe
to `580.196.07-4`, distinct from lib32's `-3` registry filenames. All 32 cached Neovim plugin directories
carry licence files, alongside the starter licence and Subarchy NOTICE.
Presence alone does not establish all redistribution conditions.

## Current candidate, 2026-11-20

The audit above was written against main `702f9e0` and core `0.0.0-634`.
The candidate now under qualification is main `9e32591` with core
`0.0.0-638` (published to stable and edge in Gitea run 23109, 2026-11-16,
per the #84 comment). Main is held there until the tag ([[pending-decisions]],
#258). The licence gate is open as #261; the remaining notice checks are
#283. Nothing in this note was rechecked against `0.0.0-638`.

## Remaining limits

The final ISO bytes were not retained by the automatic run. The logs ZIP
is not the image. No image hash, filesystem notice coverage or final-image
licence pass is claimed here. After this fix is reviewed and the intended
source is settled, obtain the real image through one manual ISO workflow,
then record its hash, size, source, package versions and notice hashes.
Qualification of older main remains scoped to its original bytes.

Several other archives have no external package licence file, or retain
notices inside application resources. The section below records each
disposition from the recipes; it does not turn that unfinished work into a
pass.

## Notice matrix and readback, 2026-11-28

The unfinished matrix named above is now in the repository as
`packaging/notice-matrix.tsv`. The earlier private matrix was not available
to this change and nothing from it is copied; the repository matrix was
rebuilt from the recipes at main `30c9436`, one row per package output. It has
27 rows for the 27 non-debug outputs counted above, plus 9 `debug` rows for
the split debug packages makepkg builds from recipes that do not turn off
stripping (the stable database also lists them). The issue's figure
of 33 rows is not reproduced and may count something else, such as the six
retained texts under `LICENSES/`. Each row gives the licence, the installed
notice paths, the source location, a status and the owner ruling that covers
it. The rows come from recipe text, not from built archives, so they say what
each recipe installs and have not been compared with the signed packages.

Result: 20 rows have notices installed; 7 are gaps, and a new system installs all
seven by default:

| Package | Gap |
|---|---|
| `subarchy-keyring` | Installs only key files; no licence text |
| `limine-mkinitcpio-hook`, `limine-snapper-sync` | GPL-3.0 tools with no licence text installed; the recipes also build with GraalVM CE, whose notice is not installed |
| `localsend-bin` | Apache-2.0 application; the recipe installs no LICENSE |
| `proton-mail-bin`, `proton-authenticator-bin` | GPL-3.0-or-later applications from `.deb` payloads; no licence text installed (authenticator's payload was not inspected), and no corresponding-source location is recorded |
| `proton-pass-cli` | GPL-3.0-or-later; the recipe installs CHANGELOG.md, no LICENSE |

Weaker rows stay marked present: `proton-pass-bin` installs the `.deb`'s
copyright file, which was not read for Proton's own GPL code;
`nvidia-580xx-dkms` installs the vendor LICENSE only; `subarchy-nvim`'s plugin
trees carry their own licence files, which the readback does not cover;
`ufw-docker` installs its LICENSE as a directory
(`/usr/share/licenses/ufw-docker/LICENSE/LICENSE`) because its recipe passes
`install -t` a file path. cliamp's go-librespot source delivery stays under
#84.

Owner rulings (K1, 2026-11-28, #261): `displaylink` and the five NVIDIA 580xx
packages stay in the registry on the vendors' terms, and the earlier
acceptance of Anthropic's terms for `claude-code` stands. Those are recorded
in the matrix's `accepted` column. No notice gap was accepted. The seven gaps
are open for the owner to fix or accept, and #261 d2 folded the origin-header
sweep into this work.

Installed-system readback: `tools/iso/install-test.py` now checks, on the
installed guest, that each package in the matrix that the install lists name
owns its notice files (`pacman -Qqo`, non-empty) and prints a failure naming
the package and path. It checks 24 paths over the 11 packages with
notices that the install lists name, and prints the gaps it did not check. The helpers have unit tests in
`tools/test/test_install_checks.py`. The check runs only in the VM install
test, on main or a manual Gitea run; it was not run on the development host, so no readback
result is recorded here. Record the first run's output under this heading.

DisplayLink: until 2026-11-28 its recipe used makepkg's defaults, so the
published 6.4-1 had `DisplayLinkManager` stripped, which is a modification,
and a `displaylink-debug` package beside it. The EULA (section 1.4) allows
distribution only without modification, which #261 b1 relies on. From 6.4-2
the recipe sets `!strip !debug` and the matrix test checks it. Removing 6.4-1
and `displaylink-debug` from the registry is the owner's call.

Origin headers: `LICENSES/origin-files.tsv` lists the 66 tracked files outside
`docs/` and `LICENSES/` that name Omarchy or a rice port, including the
Omarchy Obsidian theme under `.obsidian/` and three AUR recipe files, each with a disposition, and
`tools/test/origin-headers-test.py` (in `make docs-check`) fails on an
unlisted file or a missing pointer. Eight files carry the pointer to
`LICENSES/Omarchy-MIT.txt`; this sweep added it to
`default/shell/functions.sh`, which borrows Omarchy's `ga` and `gd`. Two files
name Omarchy, MIT and the copyright holder in their own comments. The rest are
behaviour-only ports, ports from the owner's own SUBCULT rice, the owner's
ht3 plugin protocol, or plain references. The behaviour-only claim is each
file's own statement; Omarchy is not installed on the development host, so the files were not
diffed against it.

The existing asset provenance and owner rights assertion remain recorded
as supplied. They are not independent rights proof. The prior Claude
Commercial Terms acceptance in [[0053-licence|ADR 0053]] remains the recorded
owner decision. No new contract, permission, entitlement or legal clearance
is asserted. #84, #51 and #195 remain open; the owner decides release.

## Gaps accepted, 2026-12-21

The owner accepted all seven notice gaps above for the first release (#283):
`subarchy-keyring`, `limine-mkinitcpio-hook`, `limine-snapper-sync`,
`localsend-bin`, `proton-authenticator-bin`, `proton-mail-bin` and
`proton-pass-cli` ship without the missing notices. The matrix's `accepted`
column records it, and `tools/test/notice-matrix-test.py` now fails on a gap
row with no acceptance, so a new gap cannot ship unnoticed. The packages are
unchanged.

The first installed-system readback passed on 2026-11-29 (Gitea run 23593,
main `36abb1c`, 11 packages checked; [#283](https://github.com/subculture-collective/subarchy/issues/283)).
The same readback runs again on the tagged image through the release
procedure's manual `iso.yml` run.

Related: [[0053-licence|ADR 0053]] · [[0066-versioning|ADR 0066]] · [[review-index|Review]]
