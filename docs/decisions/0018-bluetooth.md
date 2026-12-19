---
title: "ADR 0018: Bluetooth"
type: decision
status: accepted
adr: 18
created: 2026-11-06
updated: 2026-12-19
tags: [decision, adr, system]
aliases: [ADR 0018, S5, Bluetooth]
---

# ADR 0018: Bluetooth

Decision map item S5. Accepted 2026-11-06 as the only Linux Bluetooth stack;
the owner did not object.

## Decision

**BlueZ** (`bluez`, `bluez-utils`), with audio through PipeWire
([[0017-audio|ADR 0017]]).

## Consequences

The Bluetooth panel (D3) talks to BlueZ over D-Bus. Omarchy's
`install/hardware/bluetooth.sh` is the starting point.

## Progress

- 2026-12-19: LE device privacy is opt-in (#390):
  `subcult setup bluetooth privacy on` adds `Privacy = device` to
  `/etc/bluetooth/main.conf`, and `off` removes it again. BlueZ's default is
  off. The kernel then leaves this computer's identity key out of an LE
  pairing (`net/bluetooth/smp.c`, 6.18.63 and 7.3.4). Omarchy 4.6.1 reports
  that Xbox controllers drop such a pairing, and turns privacy on for new
  installs. Subarchy does not: with privacy on, the computer uses a changing
  address, which an LE device paired before cannot recognise. `on` refuses
  when a device is already known, when `main.conf` has any `Privacy` setting,
  off included, and when no adapter supports Low Energy. The change applies
  when Bluetooth next starts. No controller or headset has been tested.

Related: [[decision-map|Decision map]] · [[0017-audio|ADR 0017]]
