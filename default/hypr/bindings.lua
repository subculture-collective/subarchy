-- Full Omarchy MIT notice: LICENSES/Omarchy-MIT.txt; installed at
-- /usr/share/licenses/subarchy/Omarchy-MIT.txt.
-- Default key bindings, a small subset of Omarchy's (MIT) so muscle memory
-- carries over. Menus arrive with the Quickshell shell.

sub.bind("SUPER + RETURN", "Terminal", sub.launch("xdg-terminal-exec"))
sub.bind("SUPER + SHIFT + B", "Browser", sub.launch("xdg-open https://"))
sub.bind("SUPER + SHIFT + F", "File manager", sub.launch("dolphin"))

sub.bind("SUPER + W", "Close window", hl.dsp.window.close())
sub.bind("SUPER + Q", "Close window", hl.dsp.window.close())
sub.bind("SUPER + J", "Toggle window split", hl.dsp.layout("togglesplit"))
sub.bind("SUPER + T", "Toggle floating", hl.dsp.window.float({ action = "toggle" }))
sub.bind("SUPER + F", "Full screen", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
sub.bind("SUPER + ALT + F", "Full width", hl.dsp.window.fullscreen({ mode = "maximized" }))

sub.bind("SUPER + LEFT", "Focus left", hl.dsp.focus({ direction = "l" }))
sub.bind("SUPER + RIGHT", "Focus right", hl.dsp.focus({ direction = "r" }))
sub.bind("SUPER + UP", "Focus up", hl.dsp.focus({ direction = "u" }))
sub.bind("SUPER + DOWN", "Focus down", hl.dsp.focus({ direction = "d" }))

for workspace = 1, 10 do
  local key = "code:" .. tostring(workspace + 9) -- 1..0 on the number row
  local id = tostring(workspace)
  sub.bind("SUPER + " .. key, "Workspace " .. id, hl.dsp.focus({ workspace = id }))
  sub.bind("SUPER + SHIFT + " .. key, "Move window to workspace " .. id, hl.dsp.window.move({ workspace = id }))
end

sub.bind("SUPER + S", "Scratchpad", hl.dsp.workspace.toggle_special("scratchpad"))

sub.bind("SUPER + code:61", "Increase display scale", "subcult display scale up")
sub.bind("SUPER + ALT + code:61", "Decrease display scale", "subcult display scale down")
sub.bind("switch:on:Lid Switch", nil, "subcult display lid closed", { locked = true })
sub.bind("switch:off:Lid Switch", nil, "subcult display lid open", { locked = true })

-- Captures, on Omarchy's keys (ADR 0056). A screenshot goes to Pictures and
-- the clipboard; its notification opens satty to annotate. A second
-- Alt+Print stops the recording.
sub.bind("PRINT", "Screenshot of a region, window or display", "subcult capture screenshot")
sub.bind("SHIFT + PRINT", "Screenshot of a window", "subcult capture screenshot window")
sub.bind("CTRL + PRINT", "Screenshot of the display", "subcult capture screenshot output")
sub.bind("ALT + PRINT", "Start or stop screen recording", "subcult capture recording")
sub.bind("ALT + SHIFT + PRINT", "Start or stop screen recording with audio", "subcult capture recording --audio")

-- Dictation (ADR 0056): the first press starts voxtype's user service, which
-- is not enabled at login, then each press starts or stops dictation. With no
-- speech model downloaded it shows how to get one.
sub.bind("ALT + SPACE", "Start or stop dictation", "subcult dictation toggle")

sub.bind("SUPER + mouse:272", "Move window", hl.dsp.window.drag(), { mouse = true })
sub.bind("SUPER + mouse:273", "Resize window", hl.dsp.window.resize(), { mouse = true })

-- The power button locks. logind is told to leave a short press alone
-- (default/system/logind-power-key.conf); without the `locked` flag the
-- key does nothing at the lock screen, and holding it still powers off.
sub.bind("XF86PowerOff", "Lock", "subcult lock")

-- Leave the session cleanly through uwsm (ADR 0031).
sub.bind("SUPER + SHIFT + ESCAPE", "Log out", "uwsm stop")

-- Keys the shell handles arrive as Hyprland global shortcuts (appid
-- "subcult"), so a key press starts no process.
local function shell_key(name)
  return hl.dsp.global("subcult:" .. name)
end

-- Media keys. Volume changes show the OSD by themselves (the shell watches
-- PipeWire); the shell sets the brightness and shows the new level.
sub.bind("XF86AudioRaiseVolume", "Volume up", "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+", { locked = true, repeating = true })
sub.bind("XF86AudioLowerVolume", "Volume down", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", { locked = true, repeating = true })
sub.bind("XF86AudioMute", "Mute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", { locked = true })
sub.bind("XF86AudioMicMute", "Mute microphone", "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle", { locked = true })
sub.bind("XF86MonBrightnessUp", "Brightness up", shell_key("brightness-up"), { locked = true, repeating = true })
sub.bind("XF86MonBrightnessDown", "Brightness down", shell_key("brightness-down"), { locked = true, repeating = true })

-- Caps Lock shows its new state in the OSD. The key stays with the apps;
-- the shell reads the keyboard LED after the release.
sub.bind("Caps_Lock", "Caps Lock indicator", shell_key("capslock"),
  { release = true, transparent = true, ignore_mods = true, non_consuming = true, locked = true })

-- The launcher (ADR 0057).
sub.bind("SUPER + SPACE", "Launcher", shell_key("launcher-toggle"))
sub.bind("SUPER + CTRL + V", "Clipboard history", shell_key("clipboard"))

-- The keyboard to the dock and back; does nothing while the dock is off.
sub.bind("SUPER + D", "Dock", shell_key("dock-focus"))

-- Alt-Tab across all workspaces, most recent first (the shell's switcher).
sub.bind("ALT + TAB", "Next window", shell_key("altswitch-next"))
sub.bind("ALT + SHIFT + TAB", "Previous window", shell_key("altswitch-prev"))
-- Hyprland skips a plain release bind once another key (Tab) was released
-- during the hold; this one is transparent, ignores modifiers and leaves the
-- key to apps. Without an open switcher, commit does nothing.
for _, alt in ipairs({ "ALT_L", "ALT_R" }) do
  sub.bind("ALT + " .. alt, "Switch to the chosen window", shell_key("altswitch-commit"),
    { release = true, transparent = true, ignore_mods = true, non_consuming = true })
end
