---
title: "ADR 0053: Licence"
type: decision
status: accepted
adr: 53
created: 2026-11-06
updated: 2026-11-28
tags: [decision, adr, legal]
aliases: [ADR 0053, R5, Licence, GPL]
---

# ADR 0053: Licence

Decision map item R5. Accepted 2026-11-06.

## Decision

Subarchy's own code is licensed under the **GNU General Public License,
version 3 or later** (`GPL-3.0-or-later`). The text is in `LICENSE` at the
repository root.

The owner chose "GPL-3.0" and confirmed "or later" on 2026-11-07.

## Borrowed code keeps its licence

| Source | Licence | What that requires here |
|---|---|---|
| Omarchy (`omacom/omarchy`, `omarchy-iso`) | MIT | Keep the copyright and permission notice with copied files |
| SUBCULT rice (code) | MIT | Same |
| LazyVim starter | Apache-2.0 | Keep the licence and NOTICE, mark changed files |
| SUBCULT fonts | SIL OFL 1.1 | Ship the OFL text with the fonts |
| SUBCULT marks and artwork | Rice's `ASSETS_LICENSE.md` | Check before shipping in an image |

MIT and Apache-2.0 code can be combined into a GPL-3.0 work; the combined
distribution is then under GPL-3.0 terms.

## Options considered

| Option | Why not chosen |
|---|---|
| MIT | Allows closed derivatives. |
| Apache-2.0 | Allows closed derivatives. |

## Third-party licences while private

The owner holds the rights to all SUBCULT assets and is not concerned with
third-party licences while the repository stays private (2026-11-07). The
licence checks listed below become a release gate before anything is made
public.

## Consequences

- Forks and derivatives of Subarchy's code must stay open under the GPL.
- Copied files need a header recording their origin and original licence.
- Community shell plugins ported under [[0035-plugin-api|ADR 0035]] need
  GPL-compatible licences.
- GPL-3.0 plugin code such as Obsidian's Advanced Tables could now be
  committed, but the vault still installs plugins from pinned releases to keep
  third-party code out of the repository.

## Progress

- 2026-11-13: the app-list packages Subarchy now rebuilds into its
  repository (`packaging/aur/`) carry these licences, to check at the
  release gate:

  | Package | Licence | Note |
  |---|---|---|
  | `claude-code` | Proprietary (Anthropic) | Anthropic's terms page, shipped as the package licence, says preinstalling Claude Code in a product requires agreeing to its Commercial Terms of Service, shipping the binary unmodified and keeping its sign-in methods. The package runs the binary as published, through a wrapper that only sets `DISABLE_UPDATES` and `DISABLE_INSTALLATION_CHECKS`. The registry is public, so adding the package redistributes the binary: the owner accepted those terms before it was added |
  | `proton-mail-bin`, `proton-pass-bin`, `proton-pass-cli`, `proton-authenticator-bin` | GPL-3.0-or-later | `proton-pass-bin` also bundles Electron (MIT) |
  | `proton-drive-cli-bin`, `cliamp`, `ttfx`, `voxtype-bin` | MIT | `voxtype-bin` ships no models; the user downloads one |
  | `localsend-bin` | Apache-2.0 |  |

  `displaylink` and the NVIDIA 580xx packages carry their vendors' own
  licences (`custom`); their redistribution terms also need checking.
- 2026-11-13: the GitHub repository is public. The third-party checks
  (SUBCULT marks and artwork under the rice's `ASSETS_LICENSE.md`, origin
  headers on borrowed files) are not recorded as done; this is the
  owner's call.

- 2026-11-15: retained the exact Omarchy MIT notice and the rice's MIT and
  asset notices under `LICENSES/`, with their source identifiers. The seven
  Omarchy-derived capture/configuration files point to the full notice;
  packaging ships all three texts beside Subarchy's GPL notice. The core
  package check compares each installed text byte for byte. The legacy
  NVIDIA 580xx 32-bit split packages now each install the extracted vendor
  `LICENSE`; this replaces a self-referencing link and a link to a package
  that was not a dependency. A packaging-function regression checks both
  packages independently. The final image and other application packages
  still need the release audit.
- 2026-11-28: the owner ruled on the release gate (#261, checklist Q20).
  This is not legal advice; the owner carries the risk.
  - **Gate (a2).** The gate passes for the tag once three checks finish:
    (i) the notice matrix in #283, (ii) a readback of the notices from an
    installed system, and (iii) the DisplayLink and NVIDIA 580xx rulings
    below, which are now made.
  - **DisplayLink (b1).** `displaylink` stays in the public registry on
    the vendor's terms. Its EULA, §1.4, allows distributing the software
    unmodified, identifiable and with the EULA included. The package ships
    `DISPLAYLINK-EULA` (`packaging/aur/displaylink/PKGBUILD`). The owner
    accepts these terms. Found the same day: the recipe used makepkg's
    defaults, so the published 6.4-1 had its binaries stripped, which the
    EULA does not allow; the #283 change sets `!strip !debug` from 6.4-2.
  - **NVIDIA 580xx (b′1).** `nvidia-580xx-utils` and
    `lib32-nvidia-580xx-utils` stay on the same footing. NVIDIA's licence,
    §2.1.2, allows redistributing the Linux driver unmodified. Both
    packages install the vendor binaries unmodified with NVIDIA's
    `LICENSE`. The owner accepts these terms.
  - **SUBCULT marks and artwork (c1).** Owner statement, 2026-11-28: the
    owner holds the rights to the SUBCULT marks and artwork and licenses
    them for distribution in Subarchy images and packages, under the
    asset notice retained in `LICENSES/SUBCULT-rice-ASSETS.txt` (the
    rice's `ASSETS_LICENSE.md`; source revision in `LICENSES/README.md`).
    Written terms for what forks may do with the marks (c2) follow after
    the first release.
  - **Origin headers (d2).** The sweep of origin headers on borrowed files
    is part of #283.
- 2026-11-28, later: the #283 checks. `packaging/notice-matrix.tsv` is the
  matrix: 27 packages, 20 with notices and 7 recorded gaps, none accepted,
  plus 9 rows for split debug packages. `displaylink` 6.4-1 was published
  stripped, which the EULA's "without modification" does not allow; from
  6.4-2 its recipe sets `!strip !debug`, and a test keeps it so.
  `tools/iso/install-test.py` reads the notices back on an installed guest;
  its first result is not yet recorded. The origin-header sweep is
  `LICENSES/origin-files.tsv`, checked by `tools/test/origin-headers-test.py`.
  See [[release-licence-notices]].

Related: [[decision-map|Decision map]] · [[0052-name-identity|ADR 0052]]
