---
title: "ADR 0032: Compositor"
type: decision
status: accepted
adr: 32
created: 2026-11-06
updated: 2026-12-19
tags: [decision, adr, session]
aliases: [ADR 0032, L4, Hyprland]
---

# ADR 0032: Compositor

Decision map item L4. Accepted 2026-11-06.

## Decision

**Hyprland**, configured in **Lua** (Hyprland 0.56.2 on the Linux workstation,
2026-11-06). Subarchy ships defaults under its own system path and the user
overrides them in `~/.config/hypr/` (R1 decides the split).

## Options considered

| Option | Why not chosen |
|---|---|
| niri | Stable scrollable tiling, but a different window model; most existing scripts and bindings would be rewritten. |
| Sway | Very stable, but little room for the branded look. |

## Borrowed from Omarchy

`default/hypr/`: `bootstrap.lua`, `omarchy.lua`, `bindings/`, `looknfeel.lua`,
`windows.lua`, `input.lua`, `envs.lua`, `nvidia.lua`, `monitor-workspaces.lua`,
`workspace-layouts.lua`, `toggles/` and helpers. Also the owner's
`~/.config/hypr` work on the Linux workstation: per-monitor workspace assignment,
topology-aware `monitors.lua`, and the dock workspace watcher.

## Consequences

- Hyprland moves fast and has broken config between releases; the staged
  stable channel ([[0026-update-model|ADR 0026]]) and CI boot test must cover
  compositor upgrades.
- Window and workspace scripts use `hyprctl` and Hyprland's IPC socket.
- The GPU session toggle ([[0006-gpu-drivers|ADR 0006]]) writes Hyprland
  environment entries.

## Progress

- 2026-11-07: Subarchy's Hyprland Lua defaults live in `default/hypr/`
  (installed to `/usr/share/subcult/default/hypr/`). The installer writes
  `~/.config/hypr/hyprland.lua`, which runs `bootstrap.lua`, loads
  `subcult.lua` and then the user's overrides (ADR 0048). Helpers are in the
  global `sub` table. The defaults so far: environment, input from
  `/etc/vconsole.conf`, gaps and borders without blur or shadows, a small
  Omarchy-derived binding set, and `dbus-update-activation-environment` at
  start. `make hypr-check` runs `Hyprland --verify-config` on them. In the VM
  test the session starts and `hyprctl` reports the defaults.

- 2026-11-15: the owner requested centred floating Files, Updates and
  utility windows. `windows.lua` floats Dolphin and the terminal class
  `subcult-utility`, sizes them relative to the monitor, and centres modal
  dialogs and other floating windows. Launcher commands, output scripts
  and the update widget use that terminal class. Bar panels are centred
  by their own host on the initiating output, with a scrolling viewport
  when their content exceeds the available screen space.

- 2026-12-19 (#402): three-finger touchpad gestures
  (`default/hypr/gestures.lua`). Sideways changes workspace; up and down
  open and close the window switcher as an overview. The user's own
  `hl.gesture` replaces a default and `sub.gestures_off()` removes them.

Related: [[decision-map|Decision map]] · [[0031-session-manager|ADR 0031]] · [[0033-portals|ADR 0033]]
