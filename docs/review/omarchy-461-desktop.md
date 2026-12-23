---
title: "Omarchy 4.6.1 desktop and application assessment"
type: review
status: active
review: done
created: 2026-12-18
updated: 2026-12-19
tags: [review, omarchy]
---

# Omarchy 4.6.1 desktop and application assessment

Review on the CI runner, 2026-12-18. Subarchy at `a96ba65` compared with
[4.5.0](https://github.com/omacom/omarchy/tree/v4.5.0) and
[4.6.1](https://github.com/omacom/omarchy/tree/v4.6.1). Paths beginning
with `omarchy-` refer to upstream `bin/`. Findings describe source behavior.
The later [[roadmap#Omarchy 4.6.1 follow-up|owner decision]] takes
precedence over the original recommendations below, including the dock,
local hosting, camera, gestures, battery history and clipboard work.

## Fixes in priority order

**Adapt — warn when the laptop drains on a weak charger.**
[BatteryModel.js](https://github.com/omacom/omarchy/blob/v4.6.1/shell/plugins/services/battery/BatteryModel.js)
checks the battery's discharge state. Subarchy's `shell/services/Alerts.qml`
listens for state changes but passes only `UPower.onBattery` to
`AlertsModel.js`. AC power can therefore suppress both 20% and 10% alerts
while the battery drains. Feed the present battery's discharge state to
the model. Keep Subarchy's thresholds and five-point hysteresis. Extend
`shell/tests/tst_alerts.qml` with AC connected while discharging, absent
battery, charge recovery and repeated readings. Verify once per crossing
on a weak dock. No state migration. Revert the input change to roll back.

**Adapt — bound large screen recordings.**
[Upstream recording](https://github.com/omacom/omarchy/blob/v4.6.1/bin/omarchy-capture-screenrecording)
considers physical pixels, scale and orientation. `bin/subcult-capture-recording`
passes the selected monitor or region at full size to automatic codec
selection. On a large display this can exceed H.264 encoder limits.
Determine the actual codec and recorder support first. Constrain affected
encodes to fit 3840 × 2160 or its portrait equivalent, preserve aspect
ratio and leave smaller captures alone. Extend `tools/test/capture-test.sh`
with scaled 5K, portrait, mixed-scale region and 1080p cases. Inspect the
resulting video dimensions, audio toggle and recording indicator on a GPU.
Keep existing files and arguments. Revert sizing independently of selection.
Silent capture is **already covered** by the default invocation.

## New workflows

**Adapt — use an existing local or tailnet model from an agent.**
[The model command](https://github.com/omacom/omarchy/blob/v4.6.1/bin/omarchy-models)
delegates to omarchy-local-ai. Its recipe lifecycle, Podman runner, GPU
toolkit, SSH pairing and sharing exceed the scope of Subarchy's
`shell/widgets/agents/Panel.qml`, which reads local Claude and Codex usage
through `internal/agentusage`. The immediate user benefit is launching a
chosen agent against a known endpoint without changing the default provider.

1. Confirm one installed agent supports a per-launch endpoint and model
   override. If it requires global account changes, defer that adapter under
   [[0047-ai-agents]]. Keep sign-in with the tool.
2. Offer an explicit launch choice for loopback or a named tailnet machine.
   Show the destination and model before sending prompts. Keep credentials
   out of arguments and logs. No listener, service discovery, model downloads,
   background polling or automatic fallback to a different provider.
3. Test with isolated endpoints, including unreachable peers, a missing model
   and an unauthorized response. Inspect request destinations. Verify that
   cancelling or removing the profile restores ordinary launch and leaves
   existing account files unchanged. New and upgraded systems start with no
   profile. Remove the optional launcher and profile to roll back.

**Defer — model hosting and generated media.** Revisit when a named workload
needs local inference and a target machine is available. Compare download
and disk size, RAM and VRAM peaks, time to first output, idle draw and
battery drain against a remote endpoint. Check stop, removal, orphaned
images and access boundaries before offering sharing. Fantasi, Flowtunes,
warmup and agent creation tools depend on runtime capabilities beyond a
text endpoint. [[0055-containers]] selects Docker. Adding Podman and GPU
runtime dependencies needs a separate packaging decision.

**Defer — dock.** The [dock](https://github.com/omacom/omarchy/tree/v4.6.1/shell/plugins/dock)
combines a grid, pinned launchers and running windows. `shell/LauncherModel.js`
already ranks favorites and `shell/AltSwitch.qml` switches windows. The
distinct benefit is seeing running and pinned apps together with a pointer.
A dock needs a surface outside the bar widget contract in [[0068-shell-plugin-api-v0]]. Revisit if
pointer users need this task. Compare time and clicks to focus a second
window on another workspace against the launcher and switcher. Require
correct monitor placement, fullscreen hiding, keyboard access and no idle
work when disabled. Keep pins separate from existing favorites during a
trial. Removing the trial must restore the original usable screen area.

**Adapt — visual monitor arrangement.** The [monitor panel](https://github.com/omacom/omarchy/tree/v4.6.1/shell/plugins/panels/monitor)
offers spatial editing. `shell/widgets/display/Widget.qml` shows a tooltip.
Reuse `internal/display` identity, profile and plan logic for a reversible
preview before saving positions. Keep the previous profile until confirmed.
Test duplicate displays, negative coordinates, rotation, fractional scale,
unplug during preview and timeout recovery. Check focused overlays and
workspace placement on reconnect. Never overwrite existing profiles on
upgrade. Revert to the saved layout and remove the optional editor.

## Other release groups

| Group and local evidence | Disposition and reason |
|---|---|
| Folio, Omaview, Plain, Omawrite, Papers and music tools vs `default/apps.toml` | **Decline** default replacements. Dolphin, yazi, swayimg, VLC, Neovim and Okular cover the basic tasks. Replacing them changes MIME associations and editor conventions under [[0043-file-manager]] and [[0045-editor]]. Integrated preview and Markdown editing remain distinct conveniences. |
| Chrome, Ladybird, prewarming, extensions, titlebars and browser policy vs `default/chromium` | **Decline** default and startup changes under [[0042-browser]]. Zen and Chromium have separate roles. **Defer** acceleration flags until the installed Arch build reproduces the NVIDIA video, Canvas or older AMD failure with a clean profile. An Omarchy package fix alone cannot establish applicability. |
| Epic, Fortnite, Game Vibes Studio, gaming tools and Moonlight vs Steam and Lutris in `default/apps.toml` | **Defer** until a requested title and supported GPU are available. [Epic setup](https://github.com/omacom/omarchy/blob/v4.6.1/bin/omarchy-install-gaming-epic) includes 32-bit libraries and conditional firmware guidance. Launcher installation alone cannot establish game compatibility. Check Secure Boot, controller, Wine synchronization, latency, idle cursor and tray behavior in the title. Keep gaming on demand under [[0044-default-apps]]. |
| Agent accounts, subscriptions, usage polling, resume, credentials, Herdr, Antigravity and GitHub setup | **Decline** central account management and automatic resume per [[0047-ai-agents]]. Upstream migration `1796127612.sh` moves its own dispatchers. Subarchy reads cached local logs. **Defer** new provider parsers until requested with sanitized fixtures. |
| Agent creation skills, developer packs, tmux helpers, .NET cleanup, Git shim and packaged Neovim tools | **Decline** importing Omarchy-specific paths, migrations and binaries. Use [[0028-developer-toolchains]] and Subarchy's editor packages. **Defer** argument completion until `internal/dispatch/metadata.go` can describe allowed values without evaluating commands. |
| Menu ties, launcher shortcuts, dock pins, layout cycling, gestures, floating titlebars and input defaults | **Decline** wholesale binding and ranking changes. `shell/LauncherModel.js` uses favorites and usage. `default/hypr/bindings.lua` owns shortcuts. **Defer** layout-specific remaps until tested with a second keyboard layout. |
| Transparent bar, glass, palette, icons, splash, wallpaper loops, keyboard lighting, lock animation and screensaver | **Decline** replacing the visual system or importing artwork. Keep [[0037-theming]], [[0038-wallpaper]] and the independent lock in [[0036-shell-components]]. **Defer** software-rendering animation changes until measured on the VM. |
| Camera, MV7+, Dropbox, dictation, biometric prompts, Tailscale naming and network panels | **Defer** additional controls until the device or service is in use and the existing `shell/widgets` controls prove insufficient. Voxtype already provides push-to-talk per [[app-list]]. Avoid new background services. |
| Battery history, charge limits, sleep drain and health | **Defer** history collection until retention and sampling costs are defined under [[0054-lightweight-battery-first]]. Keep the existing `shell/services/DellPower.qml` controls. |
| Clipboard persistence, mixed-monitor screenshots, mic meter, audio device filtering, Bluetooth discovery, signal indicators, weather, clock jumps, OSD timing, tray clicks, panel input and reload | **Defer** patches pending reproduction in Subarchy's own shell. Test source close then paste separately from history in `default/system/subcult-clipboard.service`. Exercise duplicate device names during pairing, rapid skips, stale outputs, timezone changes and reload in `tools/test/shell-headless.sh` and a live session. Keep the existing pairing flow until a wrong-device selection is demonstrated. |
| App cleanup, CLI help, regional editions, translation and manual changes | **Decline** upstream-specific cleanup and text. Preserve user data on removal. `internal/apps/plan.go` and `internal/dispatch` own local behavior. **Defer** translation expansion pending locale scope. Document accepted changes in [[0067-user-manual]]'s workflow. |

Progress 2026-12-19: argument completion was added (issue #406).
Command metadata lists fixed values and `subcult complete` prints them.

## Evidence boundary

On the CI runner the existing tests passed with
`go test ./internal/{display,apps,agentusage,clipboard,dispatch}`.
They exercise current behavior only. No live display, charger, GPU, game,
agent endpoint or external model runtime was exercised. No packages,
settings or credentials changed. Proposed changes require their own tests
on clean and upgraded profiles plus the repository checks.

Related: [[omarchy-4-6-1-review]] · [[0057-launcher]] · [[0047-ai-agents]] · [[0054-lightweight-battery-first]]
