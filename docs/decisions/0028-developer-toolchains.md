---
title: "ADR 0028: Developer toolchains"
type: decision
status: accepted
adr: 28
created: 2026-11-06
updated: 2026-11-06
tags: [decision, adr, packages, development]
aliases: [ADR 0028, P4, mise]
---

# ADR 0028: Developer toolchains

Decision map item P4. Accepted 2026-11-06.

## Decision

**mise** manages language runtimes and developer CLIs per user and per
project (`mise.toml`), with shims on `PATH`. pacman packages remain for
anything the OS itself depends on.

## Options considered

| Option | Why not chosen |
|---|---|
| System packages only | One version per language, upgraded on Arch's schedule. |
| Nix devshells | Adds the Nix store and its learning curve. |

## Borrowed from Omarchy

`install/user/mise.sh` and `mise-work.sh`, and `omarchy install` entries for
languages. Omarchy installs `mise-bin` from its repository; Arch's `extra`
has `mise` (2026.10.17 on 2026-11-06), which avoids a rebuild.

## Consequences

- OS scripts must not depend on mise-managed runtimes; they use system
  `python`, `bash` and so on.
- The Linux workstation already runs 63 tools through mise.

Related: [[decision-map|Decision map]] · [[0027-third-party-software|ADR 0027]]

## Progress, 2026-12-19

`subcult setup toolchain` (#405) sets up one project. It previews the tools
and versions with mise's dry runs, then installs the project's pins and adds
any tools named on the command line; a tool the project already pins keeps
that version. It writes only the project's config and changes no `PATH`, and
refuses to run in the home folder, where mise would write the global config.
Where mise is missing it runs `sudo pacman -S --needed mise`, which shows the
version and asks. Its previews run mise without a terminal, because mise
2026.12.12 on a terminal trusts a project's config for any command, `ls`
included.
