# packaging/aur

AUR packages Subarchy ships, rebuilt into its own repository
([ADR 0025](../../docs/decisions/0025-package-repository.md)). Each directory
holds the PKGBUILD as reviewed. Upstream sources are pinned by tag and
sha256 in the PKGBUILD.

| Package | Version | AUR commit | Needed by |
|---|---|---|---|
| `limine-mkinitcpio-hook` | 1.40.0-1 | `94ffde9c` | UKIs and Limine entries (ADR 0007, 0008) |
| `limine-snapper-sync` | 1.32.1-1 | `b3c82ade` | snapshot boot entries (ADR 0011) |
| `evdi-dkms` | 1.15.1-1 | `9f1f2b56` | the DisplayLink kernel module, built by DKMS (ADR 0050; `subcult hw packages` adds it for a `17e9` USB adapter) |
| `displaylink` | 6.4-1 | `8b49499d` | the DisplayLink manager from Synaptics' Ubuntu driver (custom EULA plus GPL2 and LGPL2.1 parts); `displaylink.service` is enabled at install when the adapter is present |
| `yay` | 13.1.0-1 | `a856562d` | the AUR helper `subcult update` runs (`yay -Sua`); Go build from the GitHub tag |
| `tzupdate` | 3.1.0-2 | `1b3c3bdf` | time zone from the network's location (ADR 0025 list); Rust build from the GitHub tag; -2 retains the source's MIT notice |
| `ufw-docker` | 251123-1 | `76e18ac8` | Docker behind ufw (ADR 0025 list); a shell script from the GitHub tag, b2sum-pinned |
| `nvidia-580xx-utils` | 580.196.07-4 (AUR: -1; see the PKGBUILD) | `0b45a070` | the 580xx driver branch for Maxwell to Pascal GPUs (ADR 0006): `nvidia-580xx-utils`, `nvidia-580xx-dkms` and `opencl-nvidia-580xx` from NVIDIA's `.run` installer, sha256-pinned, with the AUR's two kernel patches; -4 gives 64-bit OpenCL its own vendor notice |
| `lib32-nvidia-580xx-utils` | 580.196.07-3 (AUR: -1) | `489271ac` | the 32-bit libraries of the same branch (Steam, Wine): `lib32-nvidia-580xx-utils` and `lib32-opencl-nvidia-580xx`; each split package carries the vendor licence independently; `-3` avoids the registry's filename collision with the 64-bit `-2` packages |
| `claude-code` | 2.1.323-1 | `e04b815a` | the default coding agent (app list, ADR 0047): Anthropic's binary from downloads.claude.ai, sha256 as in its release manifest. Proprietary; the terms page is kept here as `legal-and-compliance.md` (the AUR fetches it unpinned). 154 MB, uploaded through the origin |
| `cliamp` | 2.4.1-1 | `544da13c` | the terminal music player (app list); Go build from the GitHub tag |
| `localsend-bin` | 1.18.2-2 | `f35ec0d6` | LocalSend file sharing (ADR 0056); upstream's `.deb`, Apache-2.0. `fuse2` dropped from depends: it is for the AppImage |
| `voxtype-bin` | 1.2.1-1 | `eb385fd6` | dictation (ADR 0056); upstream's binaries, MIT. Built with the baseline, avx2, avx512 and vulkan variants whatever the build machine; no ONNX or CUDA variants (see the PKGBUILD) |
| `ttfx` | 0.5.1-1 | `67da1790` | terminal text effects, the source of the screensaver loops (ADR 0036; the package plays recorded loops and never runs ttfx); Rust build from the GitHub tag, MIT |
| `proton-mail-bin` | 1.16.1-1 | `14d40f78` | Proton Mail and Calendar (app list); Proton's `.deb` run on Arch's `electron43`, GPL-3.0-or-later |
| `proton-pass-bin` | 1.43.1-1 | `2a471ebe` | Proton Pass desktop; Proton's `.deb` with its own Electron, GPL-3.0-or-later. 145 MB, uploaded through the origin |
| `proton-pass-cli` | 2.7.0-1 | `124cbe9a` | the Proton Pass command line (`pass-cli`); Rust build from the Git tag, b2sum-pinned, GPL-3.0-or-later. No debug package: with the AUR's debug info it is 145 MB |
| `proton-authenticator-bin` | 1.1.6-1 | `560b882a` | Proton Authenticator; Proton's `.deb`, GPL-3.0-or-later |
| `proton-drive-cli-bin` | 0.9.0-2 | `ad340ebd` | the Proton Drive command line (`proton-drive`); Proton's binary, MIT |

The Limine tools build a native binary with GraalVM (downloaded by the
PKGBUILD, sha256-pinned) and Gradle. The NVIDIA pair download the 400 MB
`.run` file from download.nvidia.com; their licence is NVIDIA's (`custom`).

`cliamp` and `proton-pass-cli` also list the C libraries they link against
as makedepends: `build.sh` and CI install only makedepends (`makepkg
--nodeps`). Proton VPN (`proton-vpn-gtk-app`, `proton-vpn-cli`) comes
from Arch's `extra` and is not rebuilt here.

`proton-pass-bin` (145 MB) and `claude-code` (154 MB) are over the 100 MB
the registry's public route accepts, like `nvidia-580xx-utils`. A
PKGBUILD here is built and published by CI and fetched by the ISO build,
so such a package is added only once its file is on edge through the
origin ([package publishing](../../docs/package-publishing.md)), and each
new version is uploaded the same way before its PKGBUILD changes. Stable
gets the file the same way when a promotion reaches that version: the
promotion stops and names it (#350).
`proton-pass-bin` keeps Proton's Electron: on Arch's Electron, Proton Pass
takes its development path: developer tools on, no rewrite of the cookie
and CORS headers its `file://` pages need for Proton's API, and the
browser-extension host looked up in a build directory.
The packaged Claude Code cannot update itself (`DISABLE_UPDATES=1`), so
every Claude Code release means a PKGBUILD bump and another upload.

`proton-mail-bin` runs on Arch's Electron, as the AUR package does.
Electron then reports an unpackaged app, so Proton Mail takes its
development path: the window is titled "Proton Mail Dev", Sentry logs in
debug mode, and it skips its certificate pinning for Proton's hosts
(Chromium's normal TLS checks still apply). Proton's own Electron would
put the package over 100 MB too.

```bash
packaging/aur/build.sh limine-mkinitcpio-hook limine-snapper-sync
```

builds each one in a fresh `archlinux:latest` container and adds the result
to `build/repo`, the local unsigned repository the ISO and install tests use.
Package checks can read the checkout's `tools/` and `default/` directories
through read-only mounts; the recipe retains its `packaging/` parent layout.
To update a package, review the new AUR PKGBUILD diff, copy it here and
update this table.

A weekly job (`.github/workflows/outdated-pins.yml`, `tools/ci/report-outdated-pins.py`) compares these pins, Pult, linecast and the Neovim lock with upstream and keeps one issue titled "Outdated pins" up to date. It changes no pin.
