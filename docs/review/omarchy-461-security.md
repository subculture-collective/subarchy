---
title: "Omarchy 4.6.1 boot, security and recovery assessment"
type: review
status: active
review: done
created: 2026-12-18
updated: 2026-12-19
tags: [review, security, omarchy]
---

# Omarchy 4.6.1 boot, security and recovery assessment

Review on the CI runner, 2026-12-18, against Subarchy `a96ba65`. Names beginning
with `omarchy-` refer to [4.6.1 commands](https://github.com/omacom/omarchy/tree/v4.6.1/bin).
Migration numbers refer to [4.6.1 migrations](https://github.com/omacom/omarchy/tree/v4.6.1/migrations).
Compared these with the [4.5.0 tree](https://github.com/omacom/omarchy/tree/v4.5.0).
The priorities below apply to this review. No live machine changed.

## First priority — avoid false assurance and failed recovery

**Adapt Secure Boot guidance and verification.** Migration 1796296710 adds
Omarchy's secure boot package. `omarchy-setup-security-secure-boot` guides
firmware entry and warns Windows users about BitLocker. Subarchy already
signs Limine, the fallback loader and UKIs before enrollment. However,
`bin/subcult-secureboot-setup` treats existing local keys outside setup mode
as enrolled and ends with an unconditional success message.
`bin/subcult-secureboot-status` promises signature status but only runs
`sbctl status`. Local files, firmware trust and enforcement are separate
facts. This matters after firmware reset, key replacement or a partial setup.

- Report each fact separately. Run a file verification check and identify
  unknown trust explicitly. Warn about other operating systems and recovery
  keys before advising a firmware reset. Offer firmware instructions without
  rebooting or changing keys automatically. Keep TPM enrollment gated.
- Ship as a CLI update for new and existing installs. Revert the CLI alone.
  Never migrate or roll back firmware keys as a side effect.
- Extend `tools/test/secureboot-test.sh` for existing keys with unknown or
  mismatched enrollment, unsigned fallback, failed verification and reruns.
  On disposable OVMF, test off, setup mode and enforcing boots with encrypted
  root, both kernels, a kernel upgrade and a snapshot. Check NVIDIA separately
  on matching hardware. Leave lockdown policy to [[0063-security-hardening]].

**Adapt recovery tests before changing boot code.** Upstream
`omarchy-boot-sync` ties each snapshot to a kernel image and supports staged
restore. Subarchy takes a pre-update snapshot in `internal/update/update.go`
and uses Limine under [[0011-snapshots]]. A successful snapshot creation
alone cannot demonstrate recovery after a kernel change. Add a disposable
VM test spanning a real kernel version change, boot the prior snapshot,
check the running kernel against its modules and unlock the encrypted root.
Repeat with the fallback kernel and Secure Boot. Record the booted subvolume,
kernel and recovery route. Discard the guest afterward. This adds test
coverage only and requires no installed-system migration.

**Decline the boot stack replacement.** Migrations 1795081508, 1795834060,
1796207640 and 1796346000 cover Direct Boot retirement, splash, keyboard
mapping and bootloader-specific snapshot handling. Keep Limine, Plymouth,
SDDM and Arch Zen/LTS per [[0007-bootloader]], [[0013-boot-splash]],
[[0030-login-manager]] and [[0004-kernel]]. The GPT guard in
`omarchy-boot-switch`, systemd-boot trials, boot store, custom CA and
prebuilt UKIs belong to a different installation path. Subarchy has no
corresponding switch. Keep cross-disk chainloading separate in #326.
`install/subarchy-install` removes stale named entries whose partition is
gone. A missing BootOrder target is distinct. **Defer** further firmware
cleanup until a reinstall fixture reproduces failure with a dangling number
and a valid foreign entry. Avoid rewriting unrelated entries.

## Update integrity and privileges

| Finding | Disposition and evidence |
|---|---|
| Expired credentials | **Already covered** for interactive updates. `internal/update/authorize.go` starts with normal sudo, stops refreshing on revocation and `cmd/subcult-update/main.go` uses foreground sudo for root steps. Keep that boundary under [[0069-update-authentication]]. No unattended reauthorization. |
| Keyring contention and permissions | **Adapt** the diagnostic checks below. `omarchy-update` pauses WKD sync and `omarchy-update-keyring` handles stray keyboxes. [ISO change 721](https://github.com/omacom/omarchy-iso/pull/721) concerns the image's keyring directory. Subarchy initializes a target with `pacstrap -K` and populates its own keyring. The reported mode problem has not been reproduced here. |
| NVIDIA files left from previous packages | **Defer** cleanup until a package transition reproduces a file conflict. Migrations 1793685083, 1796165559 and 1796247972 assume prebuilt modules for linux-omarchy. Subarchy uses DKMS under [[0006-gpu-drivers]]. `CheckDKMS` reports missing builds after a transaction and cannot repair a failed transaction. Do not delete unowned modules or overwrite local patches. |
| Third-party package prompts and polkit | **Decline** importing the curated installer policy or treating agent labels as trusted identity. Upstream `shell/plugins/polkit/requester.py` infers an agent from names. Keep `shell/PolkitDialog.qml` and the explicit privilege policy in [[0062-privilege-policy]]. Review any new installer action with #319. |
| Regional mirrors, Omarchy signing key and package pruning | **Decline** distribution-specific trust, regional routing and cleanup defaults. Subarchy uses its own repository, snapshot channel and optional orphan cleanup in `internal/update/update.go` under [[0025-package-repository]]. |

For keyring checks, test fresh ISO and installed target separately. Record
directory ownership and mode, then verify signed repository refresh as
the actual package consumer. In a disposable upgrade fixture exercise an
active WKD job, stale keybox and invalid signature. Require bounded failure
with actionable diagnostics and no weakened trust or deletion. Add tests
first. Only if contention reproduces, wait for the job with a timeout before
package refresh. No persistent timer change or keyring migration. Roll
back the updater package independently.

Result, 2026-12-19 (#380), with pacman 7.1.0 and GnuPG 2.4.9 in a disposable
Arch container on the development host:

- A lock left under another host name does not stop pacman's signature
  checks, but `pacman-key --populate`, which keyring packages run when they
  install, waits for it without limit.
- Starting gpg while another gpg rewrites `pubring.gpg` left a stray
  `pubring.kbx` within a second of repeated tries. pacman then called a
  correctly signed package corrupted. Removing the file did not restore
  trust; a new keyring from `pacman-key --init` and `--populate` did.
- `subcult update` now checks for both before pacman starts
  (`internal/update/keyring.go`, [[0026-update-model]]). An invalid package or
  database signature is still rejected by pacman, with the keyring unchanged.

The fresh ISO and an installed target were not tested separately.

## Authentication, sleep and storage

- **Already covered** for session locking. `omarchy-system-sleep-lock`
  changes timeout accounting and `omarchy-system-lock` protects a 1Password
  helper lockfile. Subarchy uses hypridle lock notification
  (`internal/idle/idle.go`, `inhibit_sleep = 3`) and an independent restarting
  service under [[0070-lock-crash-recovery]]. No equivalent helper lockfile.
  **Defer** `omarchy-system-login-recover` until a seat without a greeter
  after resume is reproduced. Restarting a display manager can end a session.
- **Decline** passwordless login and expanding fingerprint use to sudo or
  polkit. `bin/subcult-setup-fingerprint` and
  `default/pam/subcult-lock-fingerprint` scope the reader to the lock with
  faillock checks. Keep password fallback. Migrations 1787494718, 1788124236,
  1788163635 and 1788256455 for FIDO2, SSH, sudo and polkit already existed
  in 4.5.0. They do not justify rewriting local authentication files.
- **Defer** the SSH key importer and shell drive keyfiles until those
  workflows are requested. `omarchy-setup-security-sshd` validates GitHub
  names and keys. `omarchy-drive-unlock` and migration 1795799308 use
  per-drive keyfiles. Subarchy's `bin/subcult-disk-tpm` concerns the system
  disk. Do not silently copy user keys, enable remote access or delete
  password-manager data during app removal.
- **Adapt** `omarchy-hibernation-encrypted` when implementing the optional
  hibernation command in [[0014-swap-hibernation]]. No setup command found
  in `bin/` or `cmd/`. Check all candidate disk swap devices, including
  file backing storage, before enabling resume. Test zram alone, encrypted
  swap, mixed cleartext swap and unknown mapping. Refuse unsafe or unknown
  paths. Existing zram installs stay unchanged. Removal must undo only
  managed swap and resume settings and regenerate signed boot images.

## Connectivity

- **Already covered** for NetworkManager, private Wi-Fi profiles, firewall
  defaults and per-link DNS. See `install/subarchy-install`,
  `default/system/subcult-ufw-docker.service` and `internal/dns/dns.go`.
  Upstream `install/config/firewall.sh` stamps repeated rule application.
  Subarchy creates rules at install and checks Docker rules before adding
  them. **Decline** a new AliDNS preset in `omarchy-dns` given custom DNS
  and [[0020-dns]]. Keep VPN and Tailscale routing intact.
- **Defer** wrappers like `omarchy-network-wifi` and
  `omarchy-network-ethernet` until a specific gap in NetworkManager control
  is identified. Exclude saved-password output from general status.
  **Defer** extra time synchronization on reconnect until an offline boot
  followed by network recovery leaves time incorrect with the enabled
  systemd-timesyncd service. Test clock recovery before adding another timer.

## Evidence limits

Passed on the CI runner during this assessment — `go test ./internal/idle
./internal/update ./internal/dns ./cmd/subcult-update`,
`bash tools/test/secureboot-test.sh` and
`bash tools/test/migration-faillock-test.sh`. These use host tests or
fixtures. Firmware, physical resume, networking, real package transitions,
VM restore and signed image boots remain untested in this review.

Related: [[omarchy-4-6-1-review]] · [[0012-secure-boot]] · [[0026-update-model]] · [[0023-authentication]]
