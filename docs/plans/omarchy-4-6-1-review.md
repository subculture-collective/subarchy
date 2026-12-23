---
title: "Omarchy 4.6.1 catch-up review"
type: plan
status: active
created: 2026-12-18
updated: 2026-12-18
tags: [plan, omarchy]
---

# Omarchy 4.6.1 catch-up review

The [[omarchy-461-assessment|completed assessment]] records the findings,
release coverage and proposed order of work.

The owner requested a one-time review of fixes **and new capabilities**.
Identify what would improve Subarchy, what it already does and what to
leave out. The deliverable is a set of recommendations with tests for each
proposed change. Adoption decisions and implementation follow separately.

This review began as an exception to [[0001-fork-strategy|ADR 0001]].
[[0071-omarchy-reviews|ADR 0071]] now applies the wider scope at each minor
release. Keep Subarchy's identity, interfaces and ownership
of borrowed code. Record the source version and retain licence notices for
any later ports. No upstream merge, automatic sync or version renumbering.

## Comparison

The initial comparison on the CI runner on 2026-12-18 used Subarchy at `a96ba65` and the changes
from [Omarchy v4.5.0](https://github.com/omacom/omarchy/tree/v4.5.0)
(`ac2690cd`) through [v4.6.1](https://github.com/omacom/omarchy/tree/v4.6.1)
(`9cf54d39`). The starting tag comes from [[omarchy-overview]]. The
historical inventory describes a packaged install on the Linux workstation. Keep that
observation separate from this source comparison.

1. List every intervening release, including patch releases. Catalogue
   user-visible changes from release notes and reconcile them with the full
   tagged trees, migrations and linked ISO and package changes. Follow
   external references to the versions used for the release. Flag missing
   evidence. GitHub's comparison API returned only 300 files for this range.
2. Review hardware and security first. The recursive Git trees show 54 added,
   33 modified and 5 removed files under `install/hardware/`. Account for
   all 92 paths, including moves and removals. Trace shared detection helpers
   and check security changes outside that directory across installation,
   updates, privileges, networking and session locking.
3. Review fixes to existing behavior across boot, recovery, packages, ISO,
   desktop, applications, CLI and developer tools. Check both fresh installs
   and existing machines. Distinguish upstream package fixes already supplied
   by Arch from changes Subarchy needs to carry.
4. Review new workflows by what the user can do. Group related commits into
   one decision. Include other architectures in the comparison and mark
   architecture-only changes out of scope for delivery under
   [[0003-cpu-architectures|ADR 0003]].

## Initial assessments

These are starting recommendations for the review. The
[4.6.0 release](https://github.com/omacom/omarchy/releases/tag/v4.6.0)
introduces the main workflows. The
[4.6.1 release](https://github.com/omacom/omarchy/releases/tag/v4.6.1)
also covers changes delivered in separate repositories.

| Area | Recommendation and evidence needed |
|---|---|
| Secure Boot | Compare coverage first. Subarchy already has opt-in setup, Limine signing and an OVMF test under [[0012-secure-boot\|ADR 0012]]. Check firmware setup guidance, fallback boot, updates, snapshot recovery and NVIDIA DKMS with both kernels. Keep the bootloader and lockdown policy unless a demonstrated gap warrants a separate decision. |
| Dock | Assess an optional Quickshell dock against the existing bar, launcher and window switcher. Test pinned app launch, focus and window discovery across workspaces and monitors. Recommend adding it only if it improves a named task. Measure idle cost and check fullscreen, keyboard use and the disabled state. |
| Local models | Evaluate connecting an existing local or tailnet model endpoint before bundling a runtime. Assess setup, model selection, offline failure, disconnect and removal separately from hosting. Require explicit downloads and network exposure choices, no silent cloud fallback and no changes to tool-owned sign-in under [[0047-ai-agents\|ADR 0047]]. Compare CPU, GPU, disk and battery requirements. |
| Applications and gaming | Map files, media, settings, pictures, music and games to [[0044-default-apps\|existing app roles]]. Identify missing tasks before proposing replacements. Assess game compatibility separately from Secure Boot and keep gaming on demand. |
| Hardware | Check whether the [retired Dell audio workarounds](https://github.com/omacom/omarchy/commit/12ffcf2c060182b8653b40b1f8b71ffdbf8ad700) still warrant notes in `internal/hw/fixes.go` for both Zen and LTS and the shipped Cirrus firmware. The Intel Wi-Fi 7 script changed helpers but retained both PCI IDs and the same option. Check matcher equivalence before proposing a port. |
| ISO and graphics | Check whether two clean builds with identical inputs produce matching hashes and useful build metadata. The profile already uses `SOURCE_DATE_EPOCH` for naming. Check package versions and affected GPUs before recommending Chromium or Wayland workarounds. |

## Completion criteria

- Each release entry and hardware path maps to a finding or a documented
  group. Record source links, Subarchy code or absence, relevant decision,
  affected users and evidence. Distinguish tested results from source review.
- Give each finding one outcome — already covered, adopt, adapt, defer or
  decline. Explain the reason. For deferrals name the condition for review.
  For conflicts identify the decision the owner would need to revisit.
- Order proposed work by impact and dependencies. Put security regressions,
  data loss and boot failures first. Link existing issues where applicable.
  For each change specify expected behavior, migration, rollback and a
  reproducible check. List unresolved evidence and owner decisions separately.
- The review is complete when every item has a disposition and each proposed
  change has a test plan. A recommendation alone does not establish support.

## Verification for later implementation

Run `make verify` and the relevant targeted tests. For hardware, exercise
matching and nonmatching fixtures, update the generated release table and
label physical devices that remain untested per [[0050-hardware-support]].
For boot or installer changes, test an encrypted VM install, upgrade,
fallback kernel and recovery. Exercise Secure Boot both off and on when
affected. For shell changes run headless tests and check a live session.
For model integration test local and tailnet endpoints, failure and removal.
Record the build, host and date for live results. No changes to the Linux workstation,
tracker publication or release are part of this review.

Related: [[0001-fork-strategy]] · [[decision-map]] · [[roadmap]] · [[0054-lightweight-battery-first]]
