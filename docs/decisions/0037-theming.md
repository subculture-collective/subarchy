---
title: "ADR 0037: Theming system"
type: decision
status: accepted
adr: 37
created: 2026-11-06
updated: 2026-11-16
tags: [decision, adr, shell, theme, brand]
aliases: [ADR 0037, D5, Theming, Themes, Theme Tender]
---

# ADR 0037: Theming system

Decision map item D5. Accepted 2026-11-06; theme format and tool settled
2026-11-07 once the owner shared Theme Tender.

## Decision

**Theme Tender is Subarchy's theming system.** The owner's tool
([`subculture-collective/pult`](https://git.subcult.tv/subculture-collective/pult),
local checkout `~/Work/Subcult/theme-tender`; renamed **Pult** with its
0.2.0 release on 2026-11-08, binary `pult`, so the `tender` in the text
below is Pult now) applies one palette across every
installed app, changes only colours, and can undo every change. Subarchy does
not build its own palette format, template renderer or theme switcher.

- **Palette format**: Theme Tender's colour model. 26 roles with
  Catppuccin's names (`rosewater` … `crust`), ANSI 0–15, and the terminal
  specials (`background`, `foreground`, `cursor`, `selection_bg`,
  `selection_fg`). Missing roles are derived in OKLCH.
- **Templates**: Theme Tender's Mustache templates, compatible with the
  Base16 builder spec, selected per app by its registry
  (`registry/apps/<id>.yaml`).
- **Applying**: `tender apply`. The installer calls it with a profile, as
  Theme Tender's ADR 0002 already plans. The shell's theme panel calls the
  same CLI; the `tender` TUI is the full browser.
- **Catalog**: Theme Tender's catalog (iTerm2 Color Schemes, Tinted Theming,
  Catppuccin, Dracula, Gogh), with its licence rules. This replaces the
  earlier "SUBCULT plus a few classics" list.
- **Default theme: `subcult-minimal`**, the theme the Linux workstation runs today,
  converted to Theme Tender's format and used as the base for Subarchy's look
  (owner, 2026-11-07). Revised from an earlier plan to design a new palette;
  the rest of the SUBCULT rice's theme (the gradient `subcult` variant,
  affinity palettes, scenes) stays out.

  What `subcult-minimal` is (read on the Linux workstation 2026-11-07): the SUBCULT
  palette from the rice's `colors.toml` (ink `#100B19`, paper `#F0ECE4`, acid
  accent `#00FF88`, violet selection `#3B2470`) with solid 1 px violet borders
  (`rgb(8F4BC8)` active, `rgb(1F1830)` inactive); a `hyprland.lua` that turns
  off gaps, rounding, blur, shadows, dimming and animations and keeps windows
  opaque, which suits [[0054-lightweight-battery-first|ADR 0054]]; icon theme
  `Yaru-purple-dark`; keyboard RGB `#8B5CF6`; wallpapers in
  [[0038-wallpaper|ADR 0038]].
- No variants mechanism; the owner declined the rice's (2026-11-06).

## How it fits other decisions

- **Configuration ownership** ([[0048-config-ownership|ADR 0048]]): Theme
  Tender's preferred method is `include`: it writes a file it owns and one
  include line in the user's config. Subarchy's layered defaults ship that
  include line already, so Theme Tender only writes its owned file and never
  edits a Subarchy default.
- **Lightweight** ([[0054-lightweight-battery-first|ADR 0054]]): Theme Tender
  runs only when a theme is applied; nothing stays in the background.
- **Licences** ([[0053-licence|ADR 0053]]): Theme Tender's code is
  GPL-3.0-only, its templates and registry MIT. Subarchy ships it as a
  separate package.

## What Subarchy needs from Theme Tender

Theme Tender's M1 covers ghostty, kitty, alacritty, tmux, starship, lazygit,
yazi and btop. Six of those are in Subarchy. Its plan puts "branding
surfaces, GUI apps" after M4. Subarchy needs these sooner, so Subarchy
writes the registry entries and templates (MIT) and contributes them upstream:

| Target | Kind | Notes |
|---|---|---|
| Hyprland borders and groups | user config | Include into `~/.config/hypr` |
| Lock screen and screensaver | user config | Subarchy's standalone QML lock ([[0036-shell-components\|ADR 0036]]) reads a palette file; the screensaver loops re-render on theme change |
| Quickshell shell | user config | Subarchy's own shell reads a palette file |
| Qt and KDE colour scheme | user config | Dolphin, Okular, Ark, VLC (Qt 5) through `kdeglobals` or a Kvantum theme |
| GTK 3 and 4 | user config | Thunderbird, satty and other GTK apps |
| Neovim, VS Code, Obsidian | user config | Editor and notes |
| Chromium | policy | Chromium theme colour is a managed policy (Omarchy's `color.json`) |
| fzf, bat, git-delta, eza, fastfetch, swayimg | user config | CLI set from [[app-list\|App list]] |
| SDDM, Plymouth, Limine | **system**, root-owned | Theme Tender runs as the user. Subarchy's CLI applies these through polkit from a palette Theme Tender exports |

Raised in Theme Tender on 2026-11-07 (owner's request), unlabelled so the
owner decides pickup:

1. [theme-tender#19](https://git.subcult.tv/subculture-collective/theme-tender/issues/19):
   export the resolved palette or render a template without applying, for the
   root-owned targets above.
2. [theme-tender#20](https://git.subcult.tv/subculture-collective/theme-tender/issues/20):
   recognise Subarchy's layered defaults in ownership detection.
3. [theme-tender#21](https://git.subcult.tv/subculture-collective/theme-tender/issues/21):
   rename "Subcarchy" to "Subarchy" in its ADR 0002
   ([[0052-name-identity|ADR 0052]]).

## Options considered

| Option | Why not chosen |
|---|---|
| Subarchy's own palette file and templates (first version of this ADR) | Duplicates Theme Tender. |
| Palette generated from the wallpaper | Brand colours not guaranteed. |
| One fixed SUBCULT look | No re-skinning. |
| Port all 24 Omarchy themes | Theme Tender's catalog covers far more. |

## Borrowed from Omarchy

Omarchy's `default/themed/*.tpl` templates (Alacritty, Foot, Ghostty, Kitty,
btop, Chromium, Hyprland, Neovim, Helix, VS Code, Obsidian, fcitx5, keyboard
RGB, shell) are references when writing Theme Tender registry entries for the
same apps. Theme Tender's own ADR 0002 lists Omarchy as a supported backend,
which Subarchy does not use.

## Consequences

- Subarchy's theming depends on Theme Tender's progress. By 2026-11-07 its M1
  work had merged (PRs #1–#18 on 2026-11-06: colour core, catalog builder,
  registry, renderer, config editors, change record, ownership detection,
  Omarchy backend, CLI, terminal UI, signed bundle, packaging). Its README
  says "M1 in progress": `tender` works with a catalog the user builds; the
  signed data bundle and packages come later. Commands on `main`: `search`,
  `apply`, `uninstall`, `list`, `tui`, `doctor`, `version`.
- Subarchy's Phase 4 theming work becomes registry entries and templates in
  Theme Tender, plus the system-level apply for SDDM, Plymouth and Limine.
- The palette contract is Theme Tender's, versioned there (`schema: 1`).

## Progress

- 2026-11-07: `default/theme/subcult-minimal.json` holds the default theme
  in Theme Tender's palette-file format (`schema: 1`, a `theme` envelope,
  the 26 roles, ANSI 0–15 and the terminal specials); `tender palette`
  reads it as `subcult-minimal`. The shell's `palette.json` is generated
  from it by `tools/theme/gen-palette.py` and `make verify` fails when the
  two differ (issue #80).
- 2026-11-07: Theme Tender ships from `packaging/theme-tender/` (its v0.1.0
  release PKGBUILD, vendored) and is in the desktop package set; the
  installer runs `tender apply -profile default/theme/subarchy.toml` for
  the new user, and the VM test checks `tender doctor` (issue #72).

- 2026-11-08: the Hyprland, shell and lock targets (issue #100). Theme
  Tender is now **Pult** upstream (`subculture-collective/pult`, binary
  `pult`, 0.2.0); the registry entries and templates went there as
  `subarchy-shell` (the palette file the shell watches and the lock reads)
  and `subarchy-hyprland` (the colour file `default/hypr/theme.lua` runs
  after its own), both `owned` files detected through `subcult`, so Pult
  never edits a Subarchy default or `~/.config/hypr/hyprland.lua`
  (pult#77). On this side the lock program reads the palette (system file
  under the user's, through the shell's role map) and `subcult theme
  reload` runs `hyprctl reload` inside a session for Pult's reload step.
  Still to do: package Pult 0.2.0 in place of Theme Tender 0.1.0 (the
  installer and VM test still call `tender`), after which `pult apply`
  with a catalog theme recolours borders, bar and lock on a Subarchy
  install; the headless check covers the lock's palette until then.
- 2026-11-08: Pult 0.2.0 replaces Theme Tender 0.1.0 (`packaging/pult`, its
  release PKGBUILD vendored; `install/packages/desktop.txt`, the app table,
  the installer and the VM test call `pult`). The 0.2.0 registry has no
  Subarchy entries yet; they arrive with the release after pult#77.

- 2026-11-08: Qt and GTK apps (issue #101). Pult gets `gtk3` and `gtk4`
  entries (pult#78): `@import url("pult.css");` at the top of
  `~/.config/gtk-3.0/gtk.css` and `gtk-4.0/gtk.css` pulls in an owned
  stylesheet of Adwaita's and libadwaita's named colours from the palette,
  as Omarchy's glass mode imports its own stylesheet; apps read it when
  they start. Qt apps follow through qt6-base's gtk3 platform theme
  (`QT_QPA_PLATFORMTHEME=gtk3` in `default/hypr/envs.lua`, as Omarchy sets
  it), so Dolphin, Okular, Ark and VLC need no kdeglobals or Kvantum theme;
  that is the third way of the table above and the one taken. The
  screendump of a themed GTK app and Dolphin on an install waits for the
  Pult release that carries the entries.

- 2026-11-08: editors, CLI tools and Chromium (issue #102), the part that
  fits Pult as it is. Already covered: bat, git-delta and eza have Pult
  entries (bat and delta on the terminal's 16 colours, eza through its
  theme file); Neovim's `subcult` scheme reads the palette file the
  `subarchy-shell` entry writes ([[0045-editor|ADR 0045]]); fastfetch
  uses the terminal's colours by default. New: fzf through
  `FZF_DEFAULT_OPTS_FILE` (set here in `default/hypr/envs.lua` to
  `~/.config/fzf/fzfrc`), where Pult's `fzf` entry puts `--color="16"`
  (pult#79). Left for later, since Pult's `keys` method writes TOML and
  YAML only and the registry cannot enumerate Obsidian vaults or register
  a VS Code extension: swayimg (INI keys), VS Code (JSON keys and an
  extension entry), Obsidian (a theme per vault). Chromium's colour policy
  is root-owned, so it goes with SDDM, Plymouth and Limine through polkit
  (issue #103).

- 2026-11-08: the root-owned screens (issue #103). `subcult theme
  apply-system` (`cmd/subcult-theme`, `internal/systheme`) reads the
  palette Pult wrote (else Subarchy's default), checks that every value is
  a `#rrggbb` colour, and runs its privileged half through pkexec
  (`default/polkit/tv.subcult.theme.policy`, an administrator's password,
  kept as polkit does) with the colours as arguments, so root never opens a
  user file. The privileged half writes SDDM's `theme.conf` (Main.qml reads
  the roles from `config`), the colour lines of `/boot/limine.conf`'s
  preamble (branding, terminal palette from the ANSI roles, background and
  foreground; the entries stay the Limine tools'), a recoloured copy of the
  packaged Plymouth theme as `subarchy-user` with the images linked, selects
  it in `plymouthd.conf`, and Chromium's `color.json` where `/etc/chromium`
  exists. The initramfs is rebuilt only when the splash files or their
  selection changed. The VM test applies a palette twice: the first run
  rebuilds, the second changes nothing. `--elevate sudo` is for scripts
  and that test, where no polkit agent runs.

- 2026-11-12: Qt/KDE and GTK apps checked in practice (issues #77, #78),
  which corrects two claims of the 2026-11-08 notes. Measured on Arch in a
  container with Pult applying `subcult-minimal`, each app captured under
  Xvfb or a headless sway:
  - GTK: Pult's named colours do not recolour Adwaita's GTK 3 theme or
    GTK 4's built-in Adwaita-dark, whose colours are built in (a GTK 3
    window stayed `#F6F5F4`, plain GTK 4 `#353535`). Subarchy now uses
    adw-gtk3-dark (`adw-gtk-theme`, a dependency of the subarchy package,
    so upgraded installs get it too: GTK 3 falls back to light Adwaita
    when the named theme is missing), which draws GTK 3
    and plain GTK 4 apps from those names: both took base `#100B19`.
    libadwaita apps follow on either. Without Pult's file, plain GTK 4
    apps on adw-gtk3-dark show light; with it, as after every install,
    they show the palette.
  - KDE: the gtk3 platform theme gives Qt apps the palette, but KDE
    Frameworks 6 apps replace it with BreezeDark outside Plasma unless
    kdeglobals names a colour scheme. Pult gets a `kde` entry that writes
    `~/.local/share/color-schemes/Pult.colors` from the palette, and
    Subarchy ships `[UiSettings] ColorScheme=Pult` in `/etc/xdg/kdeglobals`
    plus a copy of the scheme for `subcult-minimal` in
    `/usr/share/color-schemes/` for before `pult apply` (the user's copy
    wins). Dolphin then drew base and mantle, with mauve icons. Only
    Dolphin was measured; Okular and Ark read the same key but were not
    checked. Pult writes the user's scheme only when a KDE app is
    installed (it detects `kreadconfig6`), so a KDE app installed after
    the last apply shows `subcult-minimal` until `pult apply` runs again.
    Not tested: KDE apps inside Plasma, where the system-wide
    `[UiSettings]` key may keep apps on Pult's scheme rather than the one
    chosen in System Settings.
  - swayimg: Pult gets a `swayimg` entry (5.5 and later): an owned
    `pult.lua` run by a `dofile()` line in `init.lua`. Viewer and gallery
    took base, the gallery border mauve.

  The two entries are in pult#34 (subculture-collective/pult on GitHub),
  so they reach an install with the Pult release after it. The VM test
  installs Dolphin, applies the profile again and checks a GTK 3 window,
  full screen, for the profile's base. With a Pult that has the `kde`
  entry it applies Dracula and checks Dolphin for Dracula's mantle and
  not the packaged scheme's; with Pult 0.3.0 it checks Dolphin against
  the packaged scheme only. Still not covered by a Pult entry: VS Code
  (settings.json needs JSONC key editing, which Pult's `keys` method
  lacks) and Obsidian (a theme per vault); both need Pult code. Handled
  outside Pult: Neovim (`subarchy-nvim`, [[0045-editor|ADR 0045]]) and fastfetch (the
  terminal's colours).

  Chromium, which corrects the 2026-11-08 note: Arch's `chromium` package
  has nothing under `/etc`, and nothing else created `/etc/chromium`, so
  `apply-system` never wrote the policy. It now writes `color.json`
  whether or not Chromium is installed, and the subarchy package ships
  `/etc/chromium/policies/managed/color.json` for `subcult-minimal` (in
  `backup=`), so a Chromium installed later starts in the default theme,
  or in the user's palette once `apply-system` has run.
- 2026-11-14: the system screens' logos are themeable too (ADR 0052).
  `~/.config/subcult/theme/screens.json`, beside the palette, names an art
  set for the boot, login and lock screens; `subcult theme screens set`
  writes it. `apply-system` passes the boot and login set names to the
  privileged half with the colours (`--screens boot=…,login=…`, each a
  plain name), which copies the boot set's logo into the Plymouth user
  theme, sets Limine's `interface_branding` from its `title.txt`, and
  writes the greeter's `logo=` into `theme.conf`. The lock reads the file
  at start like the palette. A Pult registry entry can own `screens.json`
  so a theme carries its screens; that needs a Pult release.

- 2026-11-15: Subarchy vendors the published Pult 0.4.0 package recipe
  and catalog (2026.11.14.0), including the KDE and swayimg entries from
  pult#34. The ISO test now requires the KDE entry and a successful
  Dracula apply, a rendered Dolphin window in Dracula's mantle, and
  restoration of the Subarchy profile; the packaged fallback alone no
  longer passes. This changes the qualification gate; the rebuilt image
  still needs its installed-system run. VS Code and Obsidian remain
  separate work on #78.

- 2026-11-15: the owner reported nearly invisible Dolphin checkboxes.
  On the Linux workstation, the installed Qt Fusion style rendered an unchecked box
  against the default window at about 1.03:1 contrast. Breeze alone was
  also too faint. Subarchy now installs Breeze, selects it as the Qt
  widget style, and sets KDE's `frameContrast` to `0.65`; the GTK platform
  theme still supplies non-KDE applications' colours and Pult still owns
  the KDE scheme. A native widget probe and an isolated real Dolphin
  preferences window on the Linux workstation confirmed visible checkbox and radio
  outlines with the default dark palette and lavender text. These checks
  used a private configuration and extracted, signature-verified Breeze
  packages; the installed release image still needs its full theme test.

- 2026-11-15: the owner requested more colour variation after the
  lavender-text preview. Pult 0.4.1 gives KDE green keyboard focus and teal
  hover/active controls, keeping blue links and purple selection. Subarchy
  vendors that published recipe and regenerates its fallback with the
  released binary, so an initial install and a later `pult apply` use the
  same role mappings. A fresh Dolphin preview on the Linux workstation confirmed the
  focus accent with the dark default palette.

- 2026-11-16: #78's remaining upstream features are merged: Pult PR #37
  edits VS Code's JSONC colour keys without an extension, and PR #38
  themes each available registered Obsidian vault. Subarchy pins their
  upstream commit `7a703f18d2a934d5c4821c24a723c0ad4863417d` as
  `0.4.1.r2.g7a703f1`, retaining the 0.4.1 catalog and the existing swayimg
  Lua integration. The recipe and PR CI run upstream tests and an isolated
  CLI apply/change/undo check for all three targets and the covered CLI
  apps. This does not establish native or installed-system acceptance;
  [[pult-app-targets|the acceptance matrix]] records those follow-ups.

Related: [[decision-map|Decision map]] · [[0048-config-ownership|ADR 0048]] · [[brand-identity|Brand identity]] · [[0038-wallpaper|ADR 0038]] · [[0039-fonts-icons|ADR 0039]]
