---
title: "ADR 0071: Review each Omarchy minor release across the distribution"
type: decision
status: accepted
adr: 71
created: 2026-12-18
updated: 2026-12-18
tags: [decision, adr, omarchy]
aliases: [ADR 0071, Omarchy release reviews]
---

# ADR 0071: Review each Omarchy minor release across the distribution

Accepted by the owner on 2026-12-18. This supersedes only the scope limit
in the 2026-11-28 progress note of [[0001-fork-strategy]] (#272, g2).

## Why expand the review

The [[omarchy-461-assessment|4.6.1 assessment]] surfaced changes outside
hardware scripts and security fixes that matter to Subarchy users. A weak
charger can mask a battery warning. Large recordings can exceed encoder
limits. A local agent could use a model running on a tailnet peer. A review
limited to the old scope would miss these workflows.

## Decision

At each stable Omarchy minor release, open one GitHub review issue. Compare
from the last reviewed tag through the latest stable patch of the new minor
available at review time. Include intervening patches and any skipped
minors. Start the next comparison at **v4.6.1**. Handle urgent fixes as
they arise under [[0026-update-model]].

1. Record the date, host, both tags and commits, Subarchy revision and
   package snapshot. Check release notes against the tagged trees,
   migrations and relevant package and ISO repositories.
2. Review security, hardware, firmware, boot and recovery first. Include
   installation, updates, applications, desktop workflows, accessibility,
   developer tools, agents, gaming, performance and power. Consider new
   capabilities as well as fixes and removals.
3. Group changes by user outcome. Cite the upstream change and local
   implementation or gap. Mark each group already covered, adopt, adapt,
   defer or decline. Explain the tradeoff and when to revisit a deferral.
   Separate source findings from measurements on named builds and devices.
4. Link existing work before filing new tickets. For accepted changes record
   priority, dependencies, acceptance tests, upgrade behavior and rollback.
   Identify any decision that needs revisiting. Close the review when each
   group has an outcome and accepted work has a tracker link. Delivery is
   tracked separately.

## Consequences

The broader review costs more time. Grouping related commits keeps it
manageable. Measure resource costs under [[0054-lightweight-battery-first]]
before changing defaults. Preserve local configuration, licensing and
source attribution. Subarchy retains its own versioning, architecture,
identity and release gates. No automatic merges, adoption or parity target.

Related: [[0001-fork-strategy]] · [[omarchy-461-assessment]] · [[roadmap]]
