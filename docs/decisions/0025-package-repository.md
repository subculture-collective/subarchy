---
title: "ADR 0025: Package repository and signing"
type: decision
status: accepted
adr: 25
created: 2026-11-06
updated: 2026-12-01
tags: [decision, adr, packages]
aliases: [ADR 0025, P1, Package repository]
---

# ADR 0025: Package repository and signing

Decision map item P1. Accepted 2026-11-06.

## Decision

- Subarchy has **its own pacman repository**, listed in `pacman.conf` with
  `SigLevel = Required`.
- It holds every Subarchy package and **rebuilds of the AUR packages
  Subarchy depends on**. Omarchy's `[omarchy]` repository is not used.
- Packages are **built in CI** from PKGBUILDs in this repository
  (`packaging/`) and signed with a Subarchy key.

AUR packages the decisions so far need, all currently served only by
`[omarchy]` on the Linux workstation (2026-11-06):

| Package | Needed by |
|---|---|
| `nvidia-580xx-dkms`, `nvidia-580xx-utils`, `lib32-nvidia-580xx-utils` | [[0006-gpu-drivers\|ADR 0006]] |
| `limine-snapper-sync` | [[0011-snapshots\|ADR 0011]] |
| `limine-mkinitcpio-hook` | [[0008-initramfs\|ADR 0008]] |
| `ufw-docker` | [[0019-firewall\|ADR 0019]] |
| `tzupdate` | [[0024-time-locale-input\|ADR 0024]] |
| `yay` | [[0027-third-party-software\|ADR 0027]] |

## Options considered

| Option | Why not chosen |
|---|---|
| Keep `[omarchy]` for AUR rebuilds | Trusts and tracks a third-party repository. |

## Hosting

First candidate: the package registry on `git.subcult.tv`. On 2026-11-06 it
reported version `28.3.0`. Gitea's documentation describes an Arch registry
at `/api/packages/{owner}/arch/{repository}/{arch}`, uploads by `PUT`, and a
verification key at `/api/packages/{owner}/arch/repository.key`. Answered
2026-11-08 (issue #44): the registry signs the database and every package it
serves with a key of its own, generated per instance and published at
`repository.key`; nothing a client uploads carries our signature into the
repository. On `git.subcult.tv` that key is `CCE8 B0F3 BCDD 601D 9097 73E4
466A A6E8 2414 53D2` ("Arch Registry", RSA 2048, created 2026-11-07). So the
trust root for the package repository is the registry's key, carried by
`subarchy-keyring`; the owner's own signing key stays for what Subarchy
publishes outside the registry (release images and their checksums). A new
registry key, or a move to a static host with `repo-add`, means a new
keyring release.

## Consequences

- A `subarchy-keyring` package installs and trusts the registry's key, like
  `omarchy-keyring` does for Omarchy's.
- CI must rebuild DKMS and AUR packages when their upstream changes, and
  rebuild against the staged Arch snapshot ([[0026-update-model|ADR 0026]]).
- The owner holds the signing key; it is on the Mac workstation (2026-11-07), and the
  owner will copy it to a second place. A rotation plan is still needed.

## Progress

- 2026-11-07: `packaging/aur/` holds the reviewed, pinned AUR PKGBUILDs for
  `limine-mkinitcpio-hook` 1.40.0 and `limine-snapper-sync` 1.32.1.
  `packaging/aur/build.sh` builds them in a clean `archlinux` container into
  the local, unsigned test repository `build/repo`. Signing and hosting are
  still open.
- 2026-11-08: `packaging/subarchy-keyring` (issue #64) ships the registry's
  key as the `subarchy` pacman keyring with full trust; its install script
  and the installer run `pacman-key --populate subarchy`, so a system is
  ready for `SigLevel = Required` on the `[subarchy]` repository the moment
  packages are published there (#67).
- 2026-11-13: the app list's AUR apps joined `packaging/aur/`, pinned and
  built in a clean container: `cliamp`, `localsend-bin`, `voxtype-bin`,
  `ttfx`, `proton-mail-bin`, `proton-pass-cli`, `proton-authenticator-bin`
  and `proton-drive-cli-bin`. The install lists name them, so new installs
  get them. `claude-code` and `proton-pass-bin` are over the registry's
  100 MB upload limit and are added after their files are uploaded through
  the origin ([[package-publishing|Package publishing]]); `proton-pass-bin`
  followed once its file was in both channels.
- 2026-11-20: a draft rotation and revocation procedure for the owner's
  release-image key and the registry key is in
  [[key-rotation|Key rotation and revocation]] (#263). It answers the
  "rotation plan is still needed" consequence on paper only: no step in it
  has been run, and it lists what must be learned about Gitea's key
  storage first. The owner's confirmation that a second copy of the
  signing key exists is **still pending on #263**; until it is given, the
  record stays as in Consequences (one copy, on the Mac workstation, stated
  2026-11-07). A weekly GitHub workflow now opens an issue ahead of the
  package token's 2027-02-06 rotation date
  ([[package-publishing#Credential custody and rotation|Package publishing]]).
- 2026-11-20: release images come in two kinds (#329,
  [[0049-installer|ADR 0049]]). The net image, expected at about 1.6 GB
  but not yet measured, is meant to fit a GitHub release asset (2 GiB per
  file) and be the main download. The full offline image (7.1 GB on
  2026-11-16) cannot, and goes to whichever host #259 chooses. What #259
  decides about checksums and signing applies to both. The live images
  now carry `subarchy-keyring`, so the net install requires the registry's
  signatures (`SigLevel = Required`).
- 2026-11-28: the owner decided how release images are hosted and signed
  (#259). The full offline image (7.1 GB), too large for a GitHub release
  file, is served from object storage (a2); the homelab host (a1) stays an
  option only if the download host is outside Cloudflare's proxy. The
  retained image is renamed `subarchy-0.0.0-x86_64.iso` without changing
  its bytes or hash (b1). A detached signature covers
  `SHA256SUMS` (c1), and both go on the GitHub release. The owner makes
  the signature by hand on the Mac workstation with the release-image key, after
  confirming the second copy of that key (#263); the public key goes on
  the site, the release and this repository, and its fingerprint in the
  release notes (d1). The release steps are #351.
- 2026-12-01: the signing key in Consequences, stated on 2026-11-07 to be
  on the Mac workstation, was not there: `gpg` on the Mac workstation found no keyring in the
  owner's account. The owner made a new key on the Mac workstation for release signing
  only (ed25519, no expiry, fingerprint
  `A5B3 6401 CB08 2011 5C02 DA44 CE72 0056 3E13 ADA0`). Its public half is
  `packaging/release-key/subarchy-release.asc`, recorded in
  [[key-rotation|Key rotation and revocation]]; it has signed nothing yet.
  The owner said the second copy will go on a remote drive. The
  confirmation on #263 is still pending.
- 2026-12-01, later: the owner confirmed on #263 that a second copy of the
  release key exists, with its revocation certificate (location class:
  remote drive, last checked readable on 2026-12-01). The second copy in
  Consequences is done. The rotation plan is
  [[key-rotation|Key rotation and revocation]], still untested.

Related: [[decision-map|Decision map]] · [[0026-update-model|ADR 0026]] · [[0027-third-party-software|ADR 0027]]
