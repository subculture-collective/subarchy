---
title: "ADR 0063: Security hardening"
type: decision
status: accepted
adr: 63
created: 2026-11-07
updated: 2026-12-21
tags: [decision, adr, security]
aliases: [ADR 0063, Hardening]
---

# ADR 0063: Security hardening

Accepted 2026-11-07. The owner asked for best practice and the agent's
recommendations.

## Decision

| Area | Setting |
|---|---|
| Mandatory access control | **AppArmor** enabled (`lsm=landlock,lockdown,yama,integrity,apparmor,bpf` on the kernel command line) with Arch's profiles; enforce mode for profiles that ship tested, complain mode otherwise |
| Kernel lockdown | `integrity` mode when Secure Boot is on ([[0012-secure-boot\|ADR 0012]]) |
| `sysctl` | `kernel.kptr_restrict=2`, `kernel.dmesg_restrict=1`, `kernel.unprivileged_bpf_disabled=1`, `net.core.bpf_jit_harden=2`, `kernel.kexec_load_disabled=1`, `fs.protected_fifos=2`, `fs.protected_regular=2`; reverse-path filtering, SYN cookies, no ICMP redirects, no source routing |
| Core dumps | Kept by systemd-coredump for crash reports ([[0056-quality-of-life\|ADR 0056]]), size-limited, setuid dumps off |
| Firewall | ufw default deny incoming ([[0019-firewall\|ADR 0019]]) |
| SSH server | Off unless the user runs the setup wizard; key-only when on |
| USB devices | No USBGuard: it blocks docks and peripherals on a laptop that changes desks; screen lock and disk encryption cover the theft case |
| Security updates | The stable channel lags Arch by about two weeks ([[0026-update-model\|ADR 0026]]). Packages named in Arch Security Advisories (security.archlinux.org) are fast-tracked to stable as soon as CI passes, and the update check flags them |

## Options considered

| Option | Why not chosen |
|---|---|
| SELinux | Little Arch support; AppArmor has Arch profiles and tooling. |
| `linux-hardened` kernel | Conflicts with the `linux-zen` choice ([[0004-kernel\|ADR 0004]]) and breaks some DKMS modules. |
| USBGuard | Too much friction for docks and peripherals. |

## Consequences

- AppArmor profiles can break apps after updates; complain mode for
  untested profiles limits that.
- `unprivileged_bpf_disabled` and `kptr_restrict` can affect profiling tools;
  a documented override exists for development sessions.
- The security fast path needs CI to watch the advisory feed.

## Progress

- 2026-11-07: AppArmor via `lsm=` with `apparmor.service`, the sysctl list
  above (`/usr/lib/sysctl.d/90-subarchy-hardening.conf`), size-limited core
  dumps, and ufw enabled with incoming denied. The VM test checks each. Not
  yet: per-profile enforce/complain choices, kernel lockdown with Secure
  Boot, the SSH wizard, and fast-tracked security updates.
- 2026-11-12: failed passwords. The owner chose to keep pam_faillock's
  lockout but make it less harsh: `deny = 10`, `unlock_time = 120` in
  `/etc/security/faillock.conf` (from `default/security/faillock.conf`).
  The pam package owns that file, so the installer copies it and a migration
  copies it on earlier installs unless the file already sets `deny` or
  `unlock_time`. Arch's defaults (3 failures, 10 minutes) had locked the
  account after three typos at the greeter. The greeter and the lock show
  faillock's own message, which says the account is locked and for how long.
- 2026-11-28: serial-console root login on the live image (#269). The live
  ISO's default boot entry passes `console=ttyS0,115200`, and a drop-in
  under `iso/profile/airootfs/etc/systemd/system/serial-getty@ttyS0.service.d/`
  logs root in there without a password, so the CI boot and install tests
  can drive it. tty1 logs root in the same way. Only the live image does
  this; the drop-in is not part of the installed system. The owner decided
  to keep it for 0.0.0 (a1), so the published image is the one CI tested,
  and to give the next image a separate serial boot entry (a3): the
  default entry stops using the serial console, and CI selects the serial
  entry. The release notes say so in one line (b1).
- 2026-12-21: the security fast path's watch is built (#291). A weekly
  GitHub workflow compares the Arch security tracker with the stable
  snapshot for the packages a new install has, and keeps one issue listing
  the fixes the snapshot lacks. A High or Critical row is the signal to
  advance early through the normal tested path and promote at once
  ([[package-publishing#Advancing early for a security fix]]).

Related: [[decision-map|Decision map]] · [[0062-privilege-policy|ADR 0062]] · [[0012-secure-boot|ADR 0012]]
