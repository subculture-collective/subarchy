---
title: "App list"
type: review
status: draft
review: pending
created: 2026-11-06
updated: 2026-11-28
tags: [review, apps]
aliases: [Default apps list, App catalogue]
---

# App list

The owner's list of apps for Subarchy, first draft 2026-11-06. The installer
and the default-app picker read it ([[0044-default-apps|ADR 0044]]). It is not
complete: gaps get filled and better picks replace these as work goes on.

Every app here is **offered** in the installer. Since 2026-11-07 the owner
preinstalls generously: install size is no longer a constraint, but anything
that runs in the background still is
([[0054-lightweight-battery-first|ADR 0054]]). Gaming stays on demand and
hardware-specific apps install on detection.

## Columns

| Column | Meaning |
|---|---|
| App | Display name |
| Role | Role it can fill; the default picker offers apps by role |
| Preinstalled | `yes` = part of the lean core; blank = offered in the installer only |
| Default | `yes` = the role's default; one per role |
| Source | `repo` (Arch), `aur` (rebuilt in Subarchy's repository, [[0025-package-repository\|ADR 0025]]), `mise` ([[0028-developer-toolchains\|ADR 0028]]), `build` (Subarchy packages it from source), `appimage` |
| Package | Package name or tool ID, checked 2026-11-06 |
| Notes | Integration needs and open points |

## Apps

### Core already decided by ADRs

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| kitty | terminal | yes | yes | repo | `kitty` | [[0040-terminal\|ADR 0040]] |
| Dolphin | file-manager | yes | yes | repo | `dolphin` | [[0043-file-manager\|ADR 0043]] |
| yazi | terminal-file-manager | yes | yes | repo | `yazi` | [[0043-file-manager\|ADR 0043]] |

### Browsers

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Zen | browser |  | yes | aur | `zen-browser-bin` | Default browser with Firefox add-ons including full uBlock Origin ([[0042-browser\|ADR 0042]]) |
| Chromium | browser | yes |  | repo | `chromium` | For web apps (Discord) and for Claude and Codex to control a signed-in browser ([[0042-browser\|ADR 0042]]) |

### Communication

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Signal | messenger | yes | yes | repo | `signal-desktop` |  |
| Discord (web app) | chat | yes | yes | web app | Chromium app window | `https://discord.com/channels/@me`, with the Vencord Web extension active in the app window; replaces Vesktop |
| Halloy | irc | yes | yes | repo | `halloy` |  |

### AI and development

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Claude Code (TUI) | agent | yes | yes | aur | `claude-code` | Preinstalled as a system package so every user has it; per-user mise installs still work ([[0047-ai-agents\|ADR 0047]]) |
| Codex (TUI) | agent | yes |  | repo | `openai-codex` | Preinstalled from Arch's `extra`; per-user mise installs still work |
| OpenCode (TUI) | agent | yes |  | repo | `opencode` | Preinstalled from Arch's `extra` (2.1.2 on 2026-11-07; the Linux workstation runs 2.2.5 through mise) |
| T3 Code Nightly | agent-gui |  | yes | aur | `t3code-nightly-bin` | AUR (0.1.8 nightly on 2026-11-07); stable is `t3code-bin`. Replaces the hand-installed AppImage on the Linux workstation |
| Ollama | model-server |  | yes | repo | `ollama` | Runs a language model on this machine; installed with `subcult model install` ([[0072-inference-runtime\|ADR 0072]]) |
| llama.cpp | model-server |  |  | repo | `llama-cpp` | The other choice of model server: a sandboxed user service |
| VS Code | editor |  |  | aur | `visual-studio-code-bin` | Microsoft build, as on the Linux workstation; Code-OSS is `code` in `extra` |
| Neovim | editor | yes | yes | repo | `neovim` | With Subarchy's LazyVim config package ([[0045-editor\|ADR 0045]]) |

### Proton (owner, 2026-11-07: preinstall everything from Proton)

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Proton Mail (with Calendar) | mail | yes | yes | aur | `proton-mail-bin` | Official desktop app; replaces Thunderbird and Proton Mail Bridge |
| Proton Pass | password-manager | yes |  | aur | `proton-pass-bin` | Desktop app; browser extension in [[0042-browser\|ADR 0042]] |
| Proton Pass CLI | password-manager | yes |  | aur | `proton-pass-cli` |  |
| Proton VPN | vpn | yes | yes | repo | `proton-vpn-gtk-app`, `proton-vpn-cli` | In Arch's `extra`; see the DNS and Tailscale note in [[0058-tailscale\|ADR 0058]] |
| Proton Authenticator | authenticator | yes | yes | aur | `proton-authenticator-bin` | 2FA codes with sync |
| Proton Drive CLI | cloud-storage | yes | yes | aur | `proton-drive-cli-bin` | Proton's official command-line client; Proton has no Linux desktop Drive app |

### Office and writing

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Obsidian | notes | yes | yes | repo | `obsidian` |  |

### Utilities and system

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Bitwarden CLI | password-manager | yes | yes | repo | `bitwarden-cli` | `bw` command |
| PipeWire Control Center | audio-routing |  | yes | aur | `pipewire-control-center` |  |
| Ark | archive | yes | yes | repo | `ark` | KDE; pairs with Dolphin |
| Popsicle | usb-flasher |  |  | aur | `popsicle` |  |
| Solaar | device-manager |  |  | repo | `solaar` | Installed when a Logitech receiver or device is detected ([[0050-hardware-support\|ADR 0050]]) |
| OpenPods (LibrePods) | device-manager |  |  | aur | `librepods` | AirPods; installed when AirPods are paired. The workstation launcher is named OpenPods and runs `librepods` |
| Print Settings | printer-setup | yes |  | repo | `system-config-printer` | CUPS is on every install ([[0022-printing\|ADR 0022]]) |
| Voxtype configuration | dictation | yes | yes | aur | `voxtype-bin` | Dictation, preinstalled for push-to-talk ([[0056-quality-of-life\|ADR 0056]]); `voxtype` (source build) also exists |

### Music and video

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| VLC | media-player | yes | yes | repo | `vlc`, `vlc-plugin-ffmpeg`, `vlc-plugin-freetype`, `vlc-plugin-ass` | `vlc` pulls `vlc-gui-qt`, which brings `vlc-plugins-base` (Ogg, Matroska, FLAC, Opus, Vorbis, MP3, AAC, VP8/9, AV1) and `vlc-plugins-video-output`. Added: FFmpeg (H.264, H.265 and most other codecs, VA-API decoding), FreeType (subtitle and on-screen text), ASS (styled subtitles). `vlc-plugins-extra` and `vlc-plugins-all` stay off. VLC 3 uses Qt 5, so it adds the Qt 5 libraries |
| cliamp | music-player | yes | yes | aur | `cliamp` | Terminal music player |
| OBS Studio | recorder | yes | yes | repo | `obs-studio` |  |
| Kdenlive | video-editor | yes | yes | repo | `kdenlive` |  |
| TuxGuitar | guitar-tab |  | yes | aur | `tuxguitar` | Guitar tablature editor and player; the only music-production app the owner chose to preinstall (2026-11-07), unmarked on 2026-11-28 (see below) |

### Graphics and 3D

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| GIMP | image-editor | yes | yes | repo | `gimp` |  |
| Pinta | image-editor |  |  | repo | `pinta` | Lighter alternative to GIMP |
| Inkscape | vector-editor | yes | yes | repo | `inkscape` |  |
| Glaxnimate | animation | yes | yes | repo | `glaxnimate` |  |
| FreeCAD | cad |  |  | repo | `freecad` |  |
| PrusaSlicer | slicer |  |  | repo | `prusa-slicer` |  |

### Games and downloads

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Steam | game-store |  |  | repo | `steam` | `multilib`; brings the 32-bit graphics libraries ([[0006-gpu-drivers\|ADR 0006]]) |
| Lutris | game-launcher |  |  | repo | `lutris` | Also brings the 32-bit libraries |
| qBittorrent | torrent | yes | yes | repo | `qbittorrent` |  |

### Core viewers and tools (gaps filled 2026-11-07)

| App | Role | Preinstalled | Default | Source | Package | Notes |
|---|---|---|---|---|---|---|
| Okular | pdf-viewer | yes | yes | repo | `okular` | Annotations, forms, signatures; reuses the KDE libraries Dolphin installs |
| swayimg | image-viewer | yes | yes | repo | `swayimg` | Wayland-native, gallery mode |
| grim + slurp + satty | screenshot | yes | yes | repo | `grim`, `slurp`, `satty` | Capture, region pick, annotate; run from a keybinding, nothing in the background |
| Launcher calculator | calculator | yes | yes | repo | `libqalculate` | Sums typed in the shell launcher |
| Qalculate! | calculator | yes |  | repo | `qalculate-qt` | Same engine: units, history, graphs |
| btop | system-monitor | yes | yes | repo | `btop` | Opens in kitty; themed from the palette |
| disktree | disk-usage |  | yes | aur | `disktree-bin` | Treemap of what fills the disk, with removal; Rust and GPUI, made for Omarchy (`github.com/tobi/disktree`). `disktree` (source build) also in the AUR |
| Pult (Theme Tender until 0.2.0) | theme-manager | yes | yes | build | `pult` (`packaging/pult`, from its release PKGBUILD) | Applies themes to every app ([[0037-theming\|ADR 0037]]); M1 code merged 2026-11-06, packages not released yet |
| gpu-screen-recorder | screen-recorder | yes | yes | repo | `gpu-screen-recorder` | Hardware-encoded; started and stopped from a keybinding or the shell |

### Command-line and terminal apps (2026-11-07)

All preinstalled, all from Arch's repositories. They are system packages so
every user and Subarchy's own scripts can rely on them; per-user mise versions
still work ([[0028-developer-toolchains|ADR 0028]]).

| Group | Packages |
|---|---|
| Basics (included without asking) | `curl`, `wget`, `rsync`, `unzip`, `7zip`, `less`, `man-db`, `man-pages`, `wl-clipboard`, `git`, `openssh` |
| Modern shell tools | `bat`, `eza`, `fd`, `ripgrep`, `fzf`, `zoxide`, `jq`, `go-yq`, `tealdeer` (tldr) |
| Terminal apps | `lazygit`, `tmux`, `fastfetch`, `lazydocker` |
| Git and forges | `github-cli`, `gitea-cli` (Arch installs the command as `gt`; Subarchy links `tea` to it), `git-delta` |
| Media | `yt-dlp`, `ffmpeg`, `imagemagick` |
| Disk usage | `dust`, `duf` |
| Containers | `docker`, `docker-compose`, `docker-buildx` ([[0055-containers\|ADR 0055]]) |
| Quality-of-life tools ([[0056-quality-of-life\|ADR 0056]]) | `wtype`, `hyprpicker`, `hyprsunset`, `tesseract`, `tesseract-data-eng`, `zbar`, `qrencode`, `udiskie`, `ddcutil`, `gcr-4`, `pacman-contrib`, `localsend-bin` (AUR; upstream's `.deb`, the source build needs a Flutter SDK download), `voxtype-bin` (AUR), `ttfx` (AUR) |
| Networking | `tailscale` ([[0058-tailscale\|ADR 0058]]) |
| Agent desktop control | `ydotool`, `grim`, `wtype`, `wl-clipboard`, `at-spi2-core`, and Subarchy's MCP server ([[0059-agent-desktop-control\|ADR 0059]]) |

Already decided elsewhere: zsh, starship and atuin
([[0041-shell-prompt|ADR 0041]]), btop, yazi, Neovim. Not preinstalled:
`plocate` (needs a daily index timer), `zellij`, `direnv`,
`just`, `hyperfine`, `tokei`.

### Chromium extensions

Installed automatically with Chromium ([[0042-browser|ADR 0042]]).

| Extension | Web Store ID | Notes |
|---|---|---|
| Claude | `fcoeoabgfenejglbffodgkkbkcdhcgfn` | Anthropic; paid Claude plan |
| ChatGPT (Codex browser control) | `hehggadaopoacecdllhhajmbjkdcmajg` | OpenAI; browser control needs the ChatGPT/Codex desktop app. On the Linux workstation that is `openai-codex-desktop`, which only `[omarchy]` carries; the AUR has `chatgpt-desktop`. Not on the app list yet |

### Rebuilt AUR apps on new installs (2026-11-13)

`claude-code`, `cliamp`, `ttfx`, `voxtype-bin`, `localsend-bin` and the Proton apps
(`proton-mail-bin`, `proton-pass-bin`, `proton-pass-cli`, `proton-authenticator-bin`,
`proton-drive-cli-bin`, with Proton VPN from `extra`) are pinned rebuilds
in `packaging/aur/` and are in `install/packages/cli.txt` and
`desktop.txt`, so every new install has them. The installer opens
LocalSend's port 53317 in ufw. Proton Mail Bridge (`protonmail-bridge`, in
`extra`) stays out: the Proton Mail desktop app replaces it.

Preinstalling Claude Code follows Anthropic's Commercial Terms of Service
([[0053-licence|ADR 0053]]).

### Repository apps on new installs (2026-11-13)

The apps `default/apps.toml` marks preinstalled that come from Arch's
repositories (Dolphin, Ark, Chromium, Signal, Halloy, Obsidian, the
Bitwarden CLI, printer settings, Qalculate, Okular, swayimg, the
screenshot tools, GPU Screen Recorder, VLC, OBS, Kdenlive, GIMP, Inkscape,
Glaxnimate and qBittorrent) are now in `install/packages/desktop.txt`.
Until then a new install had none of them, though the catalogue, the
launcher favorites and `SUPER+SHIFT+F` (Dolphin) assumed they were there.
`tools/test/apps-preinstalled-test.py` (`make docs-check`) fails when a
preinstalled app is in no install list; the AUR apps still to rebuild
(`zen-browser-bin`, `t3code-nightly-bin`, `visual-studio-code-bin`,
`pipewire-control-center`, `disktree-bin`, `tuxguitar`, `claude-code`,
`proton-pass-bin`) are named there as pending. These apps add several GB
to the ISO's offline package set.

### Unmarked on 2026-11-28 (Q10)

On 2026-11-28 the owner decided to unmark the six apps this list marked
preinstalled that no new install has (#256, checklist Q10 in
[[test-checklist]]): Zen, T3 Code Nightly, VS Code, PipeWire Control
Center, disktree and TuxGuitar. Their AUR packages are not rebuilt in
Subarchy's repository yet; `tools/test/apps-preinstalled-test.py` lists
them as pending, and checklist rows D1 and T3 expect them to be absent.
Their Preinstalled cells above are now blank, and they stay offered in the
installer. Packaging any of them is a later, separate choice.

`default/apps.toml` still marks the six `preinstalled = true`. It ships in
the core package, so unmarking it there is a code change, not part of this
note.

## Web apps

**Discord** is the one preinstalled web app (owner, 2026-11-07), with the
Vencord Web extension. Otherwise the catalogue is empty. The "install web app"
command, borrowed from Omarchy's `omarchy-webapp-install`, opens any site in
its own Chromium app window with a launcher entry.

## Gaps

All core roles have an app as of 2026-11-07. Gaps and better picks get added
here as they come up.

Apps on the Linux workstation that this list leaves out (from
[[workstation-apps|Apps on the Linux workstation]]): 1Password, Typora, Xournal++, Ardour,
Guitarix, qpwgraph, Feishin, Streamlink Twitch GUI, Chatterino,
Vivaldi, Zen, Helix, Podman Desktop, Unity Hub, GeForce NOW, Moonlight,
ProtonUp-Qt, JDownloader, TigerVNC, scrcpy, Raspberry Pi Imager, Filelight,
File Roller, Tailscale tray, BlueFerry, LibreOffice, Thunderbird.

Related: [[0044-default-apps|ADR 0044]] · [[workstation-apps|Apps on the Linux workstation]] · [[0054-lightweight-battery-first|ADR 0054]]
