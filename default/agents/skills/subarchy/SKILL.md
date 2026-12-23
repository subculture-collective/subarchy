---
name: subarchy
description: Operate a Subarchy system through its own `subcult` command line - themes, fonts, the bar, displays, power, updates, snapshots, Secure Boot, hardware setup, apps, agents and models. Use when the user asks to change or inspect something about this Subarchy machine, before editing its config files by hand.
---

# Subarchy's commands

Generated from `subcult commands --json` by `tools/agent/skill.py`; do not
edit by hand. `subcult` (also `sub`) runs `subcult <group> <action> [args]`.

## Rules

- Prefer a `subcult` command to editing files under `~/.config` or `/etc`:
  the commands keep Subarchy's defaults, the theme and the user's overrides
  apart. Files under `/usr/share/subcult` belong to the package; never
  edit them.
- Before running a command, read `subcult <group> <action> --help`; the
  table below is a summary. `subcult commands --json` lists what is
  installed now, and wins over this file if they differ.
- **sudo** marks commands that need administrator rights. They ask for the
  user's password; do not try to supply it. Give the user the command to
  run when you cannot answer a prompt.
- **dangerous** marks commands that change the system in ways that are hard
  to undo (disks, boot, keys, a reset). Tell the user what the command will
  do and get their confirmation before running one, even if they asked for
  the outcome.
- Commands with neither mark may still change settings; say what you
  changed afterwards.
- The online manual is https://subarchy.subcult.tv/docs/ and the offline
  copy opens with `subcult help manual`.

## agent

| Command | Summary | Marks |
|---|---|---|
| `subcult agent launch <agent> [--resume \| --model <name>]` | Start a coding agent in this terminal, pick one of its sessions to resume, or start it against a local model |  |
| `subcult agent usage [--json]` | Show the coding agents' token use today and this week, their pace and rate limits |  |

```bash
subcult agent launch claude
subcult agent launch codex --resume
subcult agent launch codex --model desk
subcult agent usage
subcult agent usage --json
```

## app

| Command | Summary | Marks |
|---|---|---|
| `subcult app ask <question>... \| --json` | Ask the default agent one question and print its answer; --json names the agent |  |
| `subcult app default [<role> [<id>]] [--dry-run]` | Show or set the default app per role |  |
| `subcult app install <id>... [--dry-run]` | Install apps from the catalogue | sudo |
| `subcult app list [--role ROLE] [--json]` | List the app catalogue |  |
| `subcult app remove <id>... [--dry-run]` | Remove apps installed from the catalogue | sudo, dangerous |
| `subcult app show <id> [--json]` | Show one app |  |
| `subcult app validate [file]` | Check the system and user catalogue files |  |
| `subcult app webapp install <name> <url> [--icon FILE] \| remove <name>` | Open a site as an app (a Chromium app window with its own desktop entry) |  |

```bash
subcult app ask what does zram do
subcult app ask --json
subcult app default
subcult app default browser
subcult app default browser chromium
subcult app install steam lutris
subcult app install freecad --dry-run
subcult app list
subcult app list --role browser
subcult app remove steam
subcult app show vlc
subcult app webapp install "Google Maps" maps.google.com
subcult app webapp remove "Google Maps"
```

## battery

| Command | Summary | Marks |
|---|---|---|
| `subcult battery [--json]` | Show battery health and the charge used over recent sleeps |  |
| `subcult battery clear` | Delete the recorded sleep history |  |

```bash
subcult battery
subcult battery clear
```

## calendar

| Command | Summary | Marks |
|---|---|---|
| `subcult calendar list [--json]` | Show the cached events |  |
| `subcult calendar status` | Show when the calendars last synced and how each source fared |  |
| `subcult calendar sync [--force]` | Sync the configured CalDAV, iCal and Google calendars into the cache |  |

```bash
subcult calendar list
subcult calendar status
subcult calendar sync
subcult calendar sync --force
```

## capture

| Command | Summary | Marks |
|---|---|---|
| `subcult capture recording [--audio]` | Start or stop a screen recording to the Videos folder |  |
| `subcult capture screenshot [region\|window\|output]` | Take a screenshot to the Pictures folder and the clipboard |  |

```bash
subcult capture recording
subcult capture recording --audio
subcult capture screenshot
subcult capture screenshot output
```

## channel

| Command | Summary | Marks |
|---|---|---|
| `subcult channel` | Show the update channel: stable (an Arch snapshot) or edge (the mirrors) |  |
| `subcult channel set stable \| edge` | Switch the update channel | sudo |

```bash
subcult channel
subcult channel set edge
subcult channel set stable
```

## clipboard

| Command | Summary | Marks |
|---|---|---|
| `subcult clipboard clear` | Drop the clipboard history and empty the clipboard |  |
| `subcult clipboard copy <id>` | Put a history entry back on the clipboard |  |
| `subcult clipboard list [--json]` | List the clipboard history, newest first |  |
| `subcult clipboard remove <id>` | Drop one entry from the history |  |
| `subcult clipboard show <id>` | Print a text entry, or the file holding an image entry |  |

```bash
subcult clipboard clear
subcult clipboard copy 3f2a9c1e5b7d0a4c
subcult clipboard list
subcult clipboard list --json
```

## cursor

| Command | Summary | Marks |
|---|---|---|
| `subcult cursor apply` | Rebuild the cursor in the chosen theme colour and apply it |  |
| `subcult cursor set [--role <role>] [--size 24\|32\|48]` | Choose the cursor colour (a palette role) and size |  |

```bash
subcult cursor apply
subcult cursor set --role green
subcult cursor set --size 32
```

## dell

| Command | Summary | Marks |
|---|---|---|
| `subcult dell power probe \| state [--json] \| set <quiet\|cool\|balanced\|performance> \| charging set <adaptive\|standard\|express\|primarily-ac\|custom [START STOP]>` | Dell firmware power and charging profiles |  |

```bash
subcult dell power state
subcult dell power set quiet
subcult dell power charging set custom 60 80
```

## dictation

| Command | Summary | Marks |
|---|---|---|
| `subcult dictation toggle` | Start or stop dictation, starting voxtype's daemon on first use |  |

```bash
subcult dictation toggle
```

## disk

| Command | Summary | Marks |
|---|---|---|
| `subcult disk tpm enable \| disable \| status` | Unlock the disk with the TPM instead of typing the passphrase | sudo |

```bash
sudo subcult disk tpm enable
sudo subcult disk tpm status
```

## display

| Command | Summary | Marks |
|---|---|---|
| `subcult display profile apply [<name>] [--dry-run]` | Apply a saved layout (the matching one when no name is given) |  |
| `subcult display profile list` | List the saved layouts and which one matches the connected monitors |  |
| `subcult display profile remove <name>` | Forget a saved layout |  |
| `subcult display profile save <name>` | Save the connected monitors' layout and workspaces under a name |  |
| `subcult display scale <up\|down\|1..4>` | Set the focused display's scale, or step through Omarchy's presets |  |

```bash
subcult display profile apply home-dock
subcult display profile apply --dry-run
subcult display profile list
subcult display profile remove home-dock
subcult display profile save home-dock
subcult display scale up
subcult display scale 1.6
```

## dns

| Command | Summary | Marks |
|---|---|---|
| `subcult dns` | Show each active connection's DNS trust and the DNS servers in use |  |
| `subcult dns set <untrusted\|trusted> [--connection <name>] [--dns <addr[#tls-name],...>] [--no-check]` | Switch connections between untrusted (Quad9 over TLS) and trusted (the network's DNS or your own) |  |

```bash
subcult dns
subcult dns set untrusted
subcult dns set trusted --connection Home --dns 192.0.2.200,192.0.2.57
```

## docker

| Command | Summary | Marks |
|---|---|---|
| `subcult docker sudoless` | Let your user run docker without sudo (equal to passwordless root) | sudo, dangerous |
| `subcult docker tui` | Open lazydocker with access to the Docker daemon |  |

```bash
sudo subcult docker sudoless
subcult docker tui
```

## font

| Command | Summary | Marks |
|---|---|---|
| `subcult font check <family>` | Check whether a font works in the terminal and shell |  |
| `subcult font current` | Show the family behind each font role |  |
| `subcult font import <files...>` | Add font files you own for your user |  |
| `subcult font install <name>` | Install a curated font or any Nerd Font | sudo |
| `subcult font list [--all]` | List the curated fonts, what is installed and what each role uses |  |
| `subcult font patch <family>` | Make a copy of a font with Nerd Font icons | sudo |
| `subcult font set <family> [--ui\|--serif] [--force]` | Use a font for the terminal and shell (or --ui, --serif) | sudo |

```bash
subcult font check "Dank Mono"
subcult font current
subcult font import ~/Downloads/DankMono/*.otf
subcult font install FiraCode
subcult font install UbuntuSans
subcult font list
subcult font list --all
subcult font patch "Dank Mono"
subcult font set "SpaceMono Nerd Font"
subcult font set --serif "Source Serif 4"
```

## gpu

| Command | Summary | Marks |
|---|---|---|
| `subcult gpu mode [intel\|nvidia]` | Show or choose the desktop GPU for the next login (hybrid laptops) |  |
| `subcult gpu run <command> [args...]` | Run one app on the NVIDIA GPU (PRIME render offload) |  |

```bash
subcult gpu mode
subcult gpu mode nvidia
subcult gpu run steam
subcult gpu run mpv --hwdec=nvdec video.mp4
```

## ht3

| Command | Summary | Marks |
|---|---|---|
| `subcult ht3 status <address> [--json]` | Show a connected TOZO HT3's battery and noise mode |  |

```bash
subcult ht3 status AA:BB:CC:DD:EE:FF
```

## hw

| Command | Summary | Marks |
|---|---|---|
| `subcult hw apply [--target DIR]` | Write the hardware fixes' files (modprobe, initramfs, kernel command line); the installer runs it on the target | sudo |
| `subcult hw fixes [--all] [--json \| --markdown]` | List the hardware fixes this machine gets (--all: the whole catalogue) |  |
| `subcult hw info [--json]` | Show the detected CPU, GPUs, radios, notes and matches |  |
| `subcult hw match <text>` | Exit 0 when the product name or family contains the text |  |
| `subcult hw matches [--json]` | Answer every hardware question (yes or no) |  |
| `subcult hw packages [--all]` | List the firmware, microcode and GPU driver packages this machine needs (--all: every package it could pick) |  |
| `subcult hw services` | List the system services the installer enables for this hardware |  |

```bash
sudo subcult hw apply
subcult hw apply --target /mnt
subcult hw fixes
subcult hw fixes --all --json
subcult hw fixes --all --markdown
subcult hw info
subcult hw info --json
subcult hw match XPS
subcult hw matches
subcult hw packages
subcult hw packages --all
subcult hw services
```

## idle

| Command | Summary | Marks |
|---|---|---|
| `subcult idle` | Show when the session locks, the display goes off and the machine suspends |  |
| `subcult idle apply` | Apply changed idle settings (restarts the idle service) |  |
| `subcult idle config` | Print the hypridle configuration made from the idle settings |  |

```bash
subcult idle
subcult idle apply
subcult idle config
```

## lock

| Command | Summary | Marks |
|---|---|---|
| `subcult lock` | Lock the session with Subarchy's lock screen |  |

```bash
subcult lock
```

## model

| Command | Summary | Marks |
|---|---|---|
| `subcult model delete <ollama \| llama-cpp>` | Delete a model server's downloaded models, after showing them | sudo, dangerous |
| `subcult model install [ollama \| llama-cpp]` | Install a server that runs a language model on this machine; asks before the 3 GB download | sudo |
| `subcult model remove <ollama \| llama-cpp>` | Remove a model server and Subarchy's settings for it; its models stay | sudo, dangerous |
| `subcult model share <device>...` | Let named devices on your tailnet use the running model, until you stop it or log out |  |
| `subcult model start` | Start the default model server until you stop it or shut down | sudo |
| `subcult model status` | Show the installed model servers, whether they run and how much their models take |  |
| `subcult model stop` | Stop the model server and free its memory | sudo |
| `subcult model unshare` | Stop sharing the model; it answers this machine only again |  |

```bash
subcult model delete ollama
subcult model install
subcult model install llama-cpp
subcult model remove ollama
subcult model share laptop
subcult model start
subcult model status
subcult model stop
subcult model unshare
```

## power

| Command | Summary | Marks |
|---|---|---|
| `subcult power auto [--dry-run]` | Set the power profile for the current power source |  |

```bash
subcult power auto
subcult power auto --dry-run
```

## screensaver

| Command | Summary | Marks |
|---|---|---|
| `subcult screensaver render [--user] [--out DIR] [--palette FILE] [--captures DIR] [--size WxH] [--fps N] [--force]` | Render the screensaver loops from the recorded effects in the palette |  |

```bash
subcult screensaver render --user
subcult screensaver render --out build/screensaver --palette default/theme/palette.json
```

## secureboot

| Command | Summary | Marks |
|---|---|---|
| `subcult secureboot setup` | Turn on Secure Boot with this machine's own keys | sudo, dangerous |
| `subcult secureboot status` | Show Secure Boot enforcement, firmware trust and active boot signatures |  |

```bash
sudo subcult secureboot setup
subcult secureboot status
```

## setup

| Command | Summary | Marks |
|---|---|---|
| `subcult setup bluetooth privacy on \| off` | Turn Bluetooth LE device privacy on or off, for controllers that forget their pairing | sudo |
| `subcult setup displaylink` | Install the DisplayLink dock drivers (evdi and the DisplayLink manager) | sudo |
| `subcult setup fingerprint [remove]` | Enroll a fingerprint so the lock screen takes a touch, or remove yours | sudo |
| `subcult setup toolchain [<tool>[@<version>]...]` | Set up this project's tools with mise, showing what it would install first |  |

```bash
subcult setup bluetooth privacy on
subcult setup bluetooth privacy off
subcult setup displaylink
subcult setup fingerprint
subcult setup fingerprint remove
subcult setup toolchain
subcult setup toolchain node@24 python@3.13
```

## shell

| Command | Summary | Marks |
|---|---|---|
| `subcult shell set` | Make zsh or bash your login shell |  |

```bash
subcult shell set zsh
```

## system

| Command | Summary | Marks |
|---|---|---|
| `subcult system factory reset [--keep-home] [--yes] \| list-old \| remove-old [--yes]` | Put the system back the way it was installed, from the next boot | sudo, dangerous |
| `subcult system logout` | Log out of the session | dangerous |
| `subcult system reboot` | Restart the machine | dangerous |
| `subcult system shutdown` | Turn the machine off | dangerous |
| `subcult system suspend` | Suspend the machine; the session locks first |  |

```bash
sudo subcult system factory-reset --keep-home
sudo subcult system factory-reset list-old
sudo subcult system factory-reset remove-old
subcult system logout
subcult system reboot
subcult system shutdown
subcult system suspend
```

## tailscale

| Command | Summary | Marks |
|---|---|---|
| `subcult tailscale send [--name NAME] <machine> [file...]` | Send files to a machine on your tailnet with Taildrop |  |

```bash
subcult tailscale send kilo
subcult tailscale send kilo ~/notes.pdf
```

## theme

| Command | Summary | Marks |
|---|---|---|
| `subcult theme apply-system [--dry-run] [--elevate pkexec\|sudo]` | Apply the user's palette to SDDM, Plymouth, Limine and Chromium's policy (asks for the password) | sudo |
| `subcult theme reload` | Reload what reads the theme after Pult applied one |  |
| `subcult theme screens` | Show which art set the boot, login and lock screens use, and the sets there are |  |
| `subcult theme screens add <name> <folder>` | Add an art set for this machine from a folder of boot.png, login.png, lock.png and title.txt | sudo |
| `subcult theme screens set [--boot SET] [--login SET] [--lock SET]` | Choose the art set for the boot, login or lock screen |  |

```bash
subcult theme apply-system
subcult theme apply-system --dry-run
subcult theme reload
subcult theme screens
sudo subcult theme screens add mine ~/art
subcult theme screens set --boot subarchy --login subcult
subcult theme screens set --lock subarchy
```

## thermal

| Command | Summary | Marks |
|---|---|---|
| `subcult thermal watch [--timeout <duration>]` | Print a JSON line for every trip point crossed, from the kernel's events |  |
| `subcult thermal zones [--json]` | List the thermal zones and their trip points |  |

```bash
subcult thermal watch
subcult thermal watch --timeout 30s
subcult thermal zones
```

## update

| Command | Summary | Marks |
|---|---|---|
| `subcult update [--yes] [--no-snapshot] [--dry-run]` | Update the system: snapshot, packages, migrations, cleanup | sudo |
| `subcult update check [--quiet] [--state]` | Count available package updates without installing them, retrying a failed fetch |  |
| `subcult update migrate [--pending \| --mark-all]` | Run pending migrations, or list them with --pending |  |

```bash
subcult update
subcult update --dry-run
subcult update check
subcult update migrate --pending
```
