---
title: "Pending decisions"
type: review
status: active
review: done
created: 2026-11-20
updated: 2026-12-01
tags: [review, release, decision]
aliases: [Open owner decisions, Owner decisions 2026-11-28]
---

# Pending decisions

On 2026-11-28 the owner accepted every suggested default in this note and
in the decision briefs on each issue, and answered the questions that had no
default, in a Claude Code session. This note now records those rulings, one
line per issue. The exact text of each is the "Owner decision, 2026-11-28"
comment on its issue; if this note and a comment differ, the comment holds.
The tracker is
[roadmap #250](https://github.com/subculture-collective/subarchy/issues/250).

The note keeps its name so existing links still land here. The 2026-11-20
version, with every option and its default, is in Git history. Checklist
IDs (Q1 to Q25) stay as they are in [[test-checklist]] section 13, which
marks the ones settled here. What is still open is under [[#Still open]].

## Release and channel

| Issue | Decided 2026-11-28 |
|---|---|
| [#259](https://github.com/subculture-collective/subarchy/issues/259) | a2: the 7.1 GB ISO is served from object storage (the homelab host, a1, stays an option only if the download host is outside Cloudflare's proxy); b1: the retained bytes are renamed `subarchy-0.0.0-x86_64.iso`; c1: `SHA256SUMS` is signed; d1: the owner signs by hand on the Mac workstation after #263, with the public key on the site, the release and the repository and its fingerprint in the release notes. Work: #351. |
| [#260](https://github.com/subculture-collective/subarchy/issues/260) | a3: stable receives an edge build after that build passed the install test and sat for an interval, promoted with the weekly snapshot advance; b1: a build reaches stable only if the ISO build and install test passed on that exact commit; c1: edge keeps every main commit; d: the weekly advance carries Arch security fixes, and an early advance stays #291. Work: #350. |
| [#345](https://github.com/subculture-collective/subarchy/issues/345) | Option 3: accept for 0.0.0 that stable takes Arch packages from `archive.archlinux.org` alone, listed as a known limit in the release notes. |
| [#337](https://github.com/subculture-collective/subarchy/issues/337) | Option 1: a `full-online` edition of the install test, in its own job on `v*` tags and manual runs. |
| [#339](https://github.com/subculture-collective/subarchy/issues/339) | Option 1: a CI check that every package a shipped script calls is named in an install list or in `depends=`; options 2 and 3 are not adopted for now. |
| [#269](https://github.com/subculture-collective/subarchy/issues/269) | a1: keep the serial-console root login for 0.0.0, and a3, a separate serial boot entry, for the next image; b1: recorded on [[0063-security-hardening\|ADR 0063]] and in one line of [[release-notes-0.0.0]]. |
| [#265](https://github.com/subculture-collective/subarchy/issues/265) | a1: owner first, public source, no support promise, revisited after a month without a serious fault; b2: a patch when a fix is needed, a minor release about monthly while 0.x, a new ISO on minor releases only; c1: no compatibility promise while 0.x, and migrations carry installed systems; d1 + d3: issues only, plus a `SECURITY.md` contact. |

Settled 2026-12-01: [#263](https://github.com/subculture-collective/subarchy/issues/263) (Q19). The key ADR 0025 placed on the Mac workstation
was not there, so the owner made a new release key; its public half and
fingerprint are in the repository ([[key-rotation]]). The owner confirmed
a second copy with its revocation certificate (location class: remote
drive). The #259 d1 signing no longer waits on it.

## Hardware acceptance

| Issue | Decided 2026-11-28 |
|---|---|
| [#268](https://github.com/subculture-collective/subarchy/issues/268) | a1: #51 may close with attempted rows recorded as not tested, each with a dated reason, listed in the release notes; b1: Secure Boot and TPM unlock on hardware are deferred past the tag, so Q1 is not needed first; c2: #89 is attempted, not required; d1: #98's frame finding closes as not reproducible and M4 stays an attempt. |
| [#285](https://github.com/subculture-collective/subarchy/issues/285) | Accepted in advance, not yet applied: a1 (Zen stays the default, with a documented limitation), b2 (#249 does not block the release), c1 (mixed results are ruled on what was measured), recorded where d says (#195, #249, #84, the release notes, ADR 0004 and ADR 0054). It applies to the #275 session's readings. |
| [#271](https://github.com/subculture-collective/subarchy/issues/271) | a1 for 0.0.0: untested fixes stay enabled by detection, with the tested and untested table in the release notes, and a2 (a visible label) later; b1: the table is generated from `internal/hw/fixes.go`; c3: a second test machine is decided after the first release. |

## Licence and rights (checklist Q20)

| Issue | Decided 2026-11-28 |
|---|---|
| [#261](https://github.com/subculture-collective/subarchy/issues/261) | a2: the gate passes for the tag after the #283 notice matrix, a readback of notices from an installed system, and the rulings b1 and b′1; b1: `displaylink` stays in the public registry on its EULA (§1.4); b′1: the NVIDIA 580xx packages stay on the same footing (NVIDIA's licence §2.1.2); c1: a dated owner statement on [[0053-licence\|ADR 0053]] now, c2 (terms for forks) after the release; d2: the origin-header sweep is folded into #283. Not legal advice; the owner carries the risk. |

## Small decisions from the checklist (#256)

All from [#256](https://github.com/subculture-collective/subarchy/issues/256),
every one the suggested default.

| ID | Decided 2026-11-28 |
|---|---|
| Q2 | Keep Omarchy's "Limine" firmware entry. |
| Q3 | Online installs stay on the stable snapshot. |
| Q4a | Leave out read-only LUKS unlock in the installer. |
| Q4b | Keep the visible 2 s boot menu with its beep. |
| Q5 | No change until the owner session judges I13 and I14. |
| Q6 | Accept the 1.5 s black before the shutdown splash (under #286); keep its progress bar; the sign past 16 password characters is a small issue (#352). |
| Q8 | Confirm Tailscale without a password and the sudo and polkit skip list, as in [[0062-privilege-policy\|ADR 0062]]. |
| Q9 | voxtype on Alt+Space, started on first use (#353). |
| Q10 | Ship `/etc/xdg/mimeapps.list` (#353); unmark the six missing "preinstalled" apps ([[app-list]]); CUPS after the release (#294); keep the package budget and raise it in the PR that adds a package. |
| Q11 | Finish the app list review after the release. |
| Q12 | Keep kitty's #FFFFFF cursor and the Subcult Ink scheme. |
| Q14 | Approve the 25 upscaled wallpapers; leave the other 84 out. |
| Q15 | Keep what the candidate shows; the site for user-facing URLs, the repository for PKGBUILD `url=`. |
| Q16 | restic to the monitoring host over SFTP (#276). |
| Q18 | Build factory reset with a keep-home mode (#262). |
| Q25 | No captive-portal sign-in in the first release; listed as a known limit. |
| ufw | Test whether ufw needs a `tailscale0` rule first, then decide. |
| HT3 EQ | Defer the EQ control. |

## After the first release

| Issue | Decided 2026-11-28 |
|---|---|
| [#257](https://github.com/subculture-collective/subarchy/issues/257) | a1: the site docs, generated from the code, are the manual; b1: the same pages ship on the device after the tag; c3: the cheat sheet is a launcher source on Super+K plus the manual's Keys page, both from `bindings.lua`; d2: the agent skill comes later. |
| [#270](https://github.com/subculture-collective/subarchy/issues/270) | The default cut: keep 35 commands, drop 10 and defer 2 (`system hibernation`, `setup input`); build `version` and `system kernel` first, then the smallest groups. The list is in [[cli-command-set#The cut, 2026-11-28]]. |
| [#272](https://github.com/subculture-collective/subarchy/issues/272) | Defer same-disk install and look again after two releases; defer the full plugin API; defer the desktop-control server one quarter, then recheck vendors; drop translation for now; an accessibility audit at the first minor release; drop other CPU architectures; re-inventory Omarchy by hand at each minor release (g2). |

## Still open

- [#285](https://github.com/subculture-collective/subarchy/issues/285): the
  defaults above apply once the #275 session's readings are in.
- [#275](https://github.com/subculture-collective/subarchy/issues/275): the
  owner session on the Linux workstation. Part 0 was recorded on 2026-11-21.
- [#84](https://github.com/subculture-collective/subarchy/issues/84) (Q21):
  the owner reviews the release notes' tested-hardware list, signs off and
  tags the first release.
- Q22, [#286](https://github.com/subculture-collective/subarchy/issues/286):
  the black gap before the Plymouth prompt. The 1.5 s shutdown gap (Q6) is
  listed there too.
- #98: under #268 d1 its frame finding closes as not reproducible, and M4
  stays an attempt in the #275 session. The issue itself is edited on
  GitHub.
- Q5 and the ufw `tailscale0` rule wait on a test: Q5 comes back only if
  I13 or I14 look faint in the session, and the ufw rule is decided after
  it is tested.
- Q1 (Secure Boot key custody and the TPM PCR policy) is not needed before
  the tag (#268 b1). It comes back with the Secure Boot and TPM test on
  hardware after the release.

Follow-ups filed on 2026-11-28:

- [#350](https://github.com/subculture-collective/subarchy/issues/350):
  publish main to edge only and promote tested builds to stable (from
  #260).
- [#351](https://github.com/subculture-collective/subarchy/issues/351): the
  release files: rename, `SHA256SUMS`, signature and upload (from #259).
- [#352](https://github.com/subculture-collective/subarchy/issues/352): a
  sign once the lock password passes 16 characters (Q6c, from #256).
- [#353](https://github.com/subculture-collective/subarchy/issues/353):
  voxtype on Alt+Space and the default-apps file (Q9 and Q10a, from #256).

Implementation issues these rulings unblock: #283 (notice matrix and
readback, #261), #337 (full-online install test), #339 (package check),
#262 (factory reset, Q18), #276 (restic backups, Q16), #277 (the manual with
`subcult help`, #257), #291 (early snapshot advance, #260 d), #292 (keymap
and cheat sheet, #257 c3) and #294 (printing, Q10c).

## Not in this note

The evidence for settled checklist items is in [[test-checklist]] section
13. The KVM runner notes in [[ci-runner]] are corrected under #299, not
here.

Related: [[test-checklist]] · [[release-notes-0.0.0]] · [[next-decisions]] · [[review-index|Review index]]
