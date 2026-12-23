---
title: "ADR 0022: Printing and device discovery"
type: decision
status: accepted
adr: 22
created: 2026-11-06
updated: 2026-12-21
tags: [decision, adr, system]
aliases: [ADR 0022, S8, Printing]
---

# ADR 0022: Printing and device discovery

Decision map item S8. Accepted 2026-11-06.

## Decision

- **CUPS** on every install, **socket-activated**: `cups.socket` enabled,
  `cups.service` starts only when a job or query arrives.
- **cups-browsed** and **Avahi** so driverless IPP printers on the network
  appear without drivers.
- Avahi also serves `.local` names ([[0020-dns|ADR 0020]]).

## Options considered

| Option | Why not chosen |
|---|---|
| Install printing on demand | A first print would need a setup step. |

## Borrowed from Omarchy

The package set (`cups`, `cups-filters`, `cups-pk-helper`,
`system-config-printer`) and `etc-overrides/cups-*.conf`, applied once at
install rather than on every update.

## Consequences

The Linux workstation enables `cups.service` directly; Subarchy switches it to socket
activation.

## Progress

- 2026-12-21: `system-config-printer`'s queue applet used about 42 MB in
  every session, with or without a printer (#289). A drop-in now starts it
  only when `/etc/cups/ppd` holds a saved printer, from the next sign-in
  after one is added.
- 2026-12-21 (#294): printing is installed: `cups`, `cups-filters` and
  `cups-pk-helper`, with `cups.socket` enabled. Tested with two containers
  on one network and CUPS's own IPP test printer.
  - **`cups-browsed` is left out.** Its service requires `cups.service`, so
    enabling it starts CUPS at every boot, against the first point of the
    Decision. CUPS 2.4 finds driverless printers through Avahi when an app
    asks: `lpstat -e` listed the test printer in about 1 second, and a PDF
    and a text file printed. That was CUPS 2.4.21; see the next note. What is lost is queues from CUPS servers that
    do not announce themselves as IPP printers.
  - **CUPS stays up after its first use**, until shutdown. Its
    `IdleExitTimeout` did not end it within 140 seconds. Idle it held 10 MB
    and woke zero times in 45 seconds, so its settings stay as shipped.
  - **Network:** CUPS listens on this machine only (port 631 on loopback).
    No firewall rule was added.
- 2026-12-21: on the stable snapshot (2026/11/15, CUPS 2.4.20) a found
  printer cannot be printed to directly: the job fails with `Bad device URI
  "://"`. The VM install test caught it. A printer added in Print Settings
  works on both versions, so the manual says to add it first. CUPS 2.4.21
  is in Arch snapshots from 2026/12/09 on; stable gets it when the snapshot
  moves, which is paused until the first tag
  ([[ci-runner#Weekly snapshot timer]]). The manual's note can go then.
- 2026-12-21: the stable snapshot moved to 2026/12/20, which has CUPS
  2.4.21, so a found printer prints without being added first. The manual's
  note is gone, and the VM install test prints to the found printer only.

Related: [[decision-map|Decision map]] · [[0020-dns|ADR 0020]]
