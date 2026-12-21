-- Full Omarchy MIT notice: LICENSES/Omarchy-MIT.txt; installed at
-- /usr/share/licenses/subarchy/Omarchy-MIT.txt.
-- Default key bindings, on Omarchy's keys (MIT) where it has one so muscle
-- memory carries over (ADR 0056).
--
-- This file is the one list of keys. Super+K shows what Hyprland loaded
-- from it, with your own; the manual's Keys page is made from it with
-- `make site-keys`, grouped by sub.section. Two bindings on one key fail
-- tools/test/keymap-test.sh.

-- Keys the shell handles arrive as Hyprland global shortcuts (appid
-- "subcult"), so a key press starts no process.
local function shell_key(name)
  return hl.dsp.global("subcult:" .. name)
end

local directions = { { "LEFT", "left", "l" }, { "RIGHT", "right", "r" }, { "UP", "up", "u" }, { "DOWN", "down", "d" } }

sub.section("Apps")
sub.bind("SUPER + RETURN", "Terminal", sub.launch("xdg-terminal-exec"))
sub.bind("SUPER + SHIFT + B", "Browser", sub.launch("xdg-open https://"))
sub.bind("SUPER + SHIFT + F", "File manager", sub.launch("dolphin"))
sub.bind("SUPER + SHIFT + T", "System activity (btop)", sub.launch("xdg-terminal-exec --app-id=subcult-utility btop"))
-- Dictation (ADR 0056): the first press starts voxtype's user service, which
-- is not enabled at login, then each press starts or stops dictation. With no
-- speech model downloaded it shows how to get one.
sub.bind("ALT + SPACE", "Start or stop dictation", "subcult dictation toggle")

-- The launcher (ADR 0057).
sub.section("Launcher")
sub.bind("SUPER + SPACE", "Launcher", shell_key("launcher-toggle"))
sub.bind("SUPER + K", "Keybindings", shell_key("keybindings"))
sub.bind("SUPER + CTRL + V", "Clipboard history", shell_key("clipboard"))
sub.bind("SUPER + CTRL + E", "Emoji and symbols", shell_key("symbols"))
sub.bind("SUPER + ESCAPE", "Lock, suspend, restart or shut down", shell_key("system"))

-- One set of copy and paste keys for every app: terminals get Ctrl+Shift,
-- the rest Ctrl. The key goes to whatever has the focus, the launcher over
-- a terminal included. Down and up are sent apart, as Omarchy does, because
-- send_shortcut can leave the key repeating.
sub.section("Clipboard")
local terminals = { kitty = true, foot = true, footclient = true, Alacritty = true, ["subcult-utility"] = true,
  ["org.wezfurlong.wezterm"] = true, ["com.mitchellh.ghostty"] = true }

-- The active window stays the same while a shell panel has the keyboard.
local function in_terminal()
  for _, layer in ipairs(hl.get_layers()) do
    if layer.mapped and layer.keyboard_interactivity == 1 then
      return false
    end
  end
  local window = hl.get_active_window()
  return window ~= nil and terminals[window.class] == true
end

local function send(key, terminal_mods)
  return function()
    local mods = terminal_mods and in_terminal() and terminal_mods or "CTRL"
    hl.dispatch(hl.dsp.send_key_state({ mods = mods, key = key, state = "down" }))
    hl.timer(function()
      hl.dispatch(hl.dsp.send_key_state({ mods = mods, key = key, state = "up" }))
    end, { timeout = 50, type = "oneshot" })
  end
end

sub.bind("SUPER + C", "Copy", send("C", "CTRL SHIFT"))
sub.bind("SUPER + V", "Paste", send("V", "CTRL SHIFT"))
sub.bind("SUPER + X", "Cut", send("X"))
sub.bind("SUPER + A", "Select all", send("A"))

sub.section("Windows")
sub.bind("SUPER + W", "Close window", hl.dsp.window.close())
sub.bind("SUPER + Q", "Close window", hl.dsp.window.close())
sub.bind("SUPER + F", "Full screen", hl.dsp.window.fullscreen({ mode = "fullscreen" }))
sub.bind("SUPER + ALT + F", "Full width", hl.dsp.window.fullscreen({ mode = "maximized" }))
sub.bind("SUPER + T", "Float or tile", hl.dsp.window.float({ action = "toggle" }))
sub.bind("SUPER + J", "Turn the split", hl.dsp.layout("togglesplit"))
-- Floating, above the rest and on every workspace; again puts it back.
sub.bind("SUPER + O", "Pop out and pin, or put back", function()
  local window = hl.get_active_window()
  if not window then
    return
  end
  if window.pinned then
    hl.dispatch(hl.dsp.window.pin())
    hl.dispatch(hl.dsp.window.float({ action = "toggle" }))
  else
    if not window.floating then
      hl.dispatch(hl.dsp.window.float({ action = "toggle" }))
    end
    hl.dispatch(hl.dsp.window.pin())
  end
end)
for _, d in ipairs(directions) do
  sub.bind("SUPER + " .. d[1], "Focus " .. d[2], hl.dsp.focus({ direction = d[3] }))
end
for _, d in ipairs(directions) do
  sub.bind("SUPER + SHIFT + " .. d[1], "Swap window " .. d[2], hl.dsp.window.swap({ direction = d[3] }))
end
-- The - and = keys, by position on the keyboard.
sub.bind("SUPER + code:20", "Move the right edge left", hl.dsp.window.resize({ x = -100, y = 0, relative = true }), { repeating = true })
sub.bind("SUPER + code:21", "Move the right edge right", hl.dsp.window.resize({ x = 100, y = 0, relative = true }), { repeating = true })
sub.bind("SUPER + SHIFT + code:20", "Move the bottom edge up", hl.dsp.window.resize({ x = 0, y = -100, relative = true }), { repeating = true })
sub.bind("SUPER + SHIFT + code:21", "Move the bottom edge down", hl.dsp.window.resize({ x = 0, y = 100, relative = true }), { repeating = true })
-- Alt-Tab across all workspaces, most recent first (the shell's switcher).
sub.bind("ALT + TAB", "Next window", shell_key("altswitch-next"))
sub.bind("ALT + SHIFT + TAB", "Previous window", shell_key("altswitch-prev"))
-- Letting go of Alt chooses. Hyprland skips a plain release bind once
-- another key (Tab) was released during the hold; this one is transparent,
-- ignores modifiers and leaves the key to apps. Without an open switcher,
-- commit does nothing. No description: it is not a key to look up.
for _, alt in ipairs({ "ALT_L", "ALT_R" }) do
  sub.bind("ALT + " .. alt, nil, shell_key("altswitch-commit"),
    { release = true, transparent = true, ignore_mods = true, non_consuming = true })
end
-- The keyboard to the dock and back; does nothing while the dock is off.
sub.bind("SUPER + D", "Dock", shell_key("dock-focus"))

sub.section("Window groups")
sub.bind("SUPER + G", "Group windows, or ungroup", hl.dsp.group.toggle())
sub.bind("SUPER + ALT + G", "Move window out of the group", hl.dsp.window.move({ out_of_group = true }))
for _, d in ipairs(directions) do
  sub.bind("SUPER + ALT + " .. d[1], "Move window into the group " .. d[2], hl.dsp.window.move({ into_group = d[3] }))
end
sub.bind("SUPER + ALT + TAB", "Next window in the group", hl.dsp.group.next())
sub.bind("SUPER + ALT + SHIFT + TAB", "Previous window in the group", hl.dsp.group.prev())

sub.section("Workspaces")
local function number_row(mods, description, action)
  for workspace = 1, 10 do
    local id = tostring(workspace)
    sub.bind(mods .. " + code:" .. tostring(workspace + 9), description .. " " .. id, action(id)) -- 1..0 on the number row
  end
end
number_row("SUPER", "Workspace", function(id) return hl.dsp.focus({ workspace = id }) end)
number_row("SUPER + SHIFT", "Move window to workspace", function(id) return hl.dsp.window.move({ workspace = id }) end)
number_row("SUPER + SHIFT + ALT", "Move window, but stay here, to workspace",
  function(id) return hl.dsp.window.move({ workspace = id, follow = false }) end)
sub.bind("SUPER + TAB", "Next workspace", hl.dsp.focus({ workspace = "m+1" }))
sub.bind("SUPER + SHIFT + TAB", "Previous workspace", hl.dsp.focus({ workspace = "m-1" }))
sub.bind("SUPER + CTRL + TAB", "Last used workspace", hl.dsp.focus({ workspace = "previous_per_monitor" }))
sub.bind("SUPER + S", "Scratchpad", hl.dsp.workspace.toggle_special("scratchpad"))
sub.bind("SUPER + ALT + S", "Move window to the scratchpad", hl.dsp.window.move({ workspace = "special:scratchpad", follow = false }))
-- The first press opens a terminal there; it stays until you close it.
hl.workspace_rule({ workspace = "special:terminal", on_created_empty = sub.launch("xdg-terminal-exec") })
sub.bind("SUPER + code:49", "Drop-down terminal", hl.dsp.workspace.toggle_special("terminal"))

sub.section("Displays")
sub.bind("CTRL + ALT + TAB", "Focus the next display", hl.dsp.focus({ monitor = "+1" }))
sub.bind("CTRL + ALT + SHIFT + TAB", "Focus the previous display", hl.dsp.focus({ monitor = "-1" }))
for _, d in ipairs(directions) do
  sub.bind("SUPER + CTRL + SHIFT + " .. d[1], "Move window to the display " .. d[2], hl.dsp.window.move({ monitor = d[3] }))
end
for _, d in ipairs(directions) do
  sub.bind("SUPER + SHIFT + ALT + " .. d[1], "Move workspace to the display " .. d[2], hl.dsp.workspace.move({ monitor = d[3] }))
end
sub.bind("SUPER + code:61", "Increase display scale", "subcult display scale up")
sub.bind("SUPER + ALT + code:61", "Decrease display scale", "subcult display scale down")
local function zoom(change)
  return function()
    local now = hl.get_config("cursor.zoom_factor") or 1
    hl.config({ cursor = { zoom_factor = change == 0 and 1 or now + change } })
  end
end
sub.bind("SUPER + CTRL + Z", "Zoom in around the pointer", zoom(1))
sub.bind("SUPER + CTRL + ALT + Z", "Zoom back out", zoom(0))
sub.bind("switch:on:Lid Switch", nil, "subcult display lid closed", { locked = true })
sub.bind("switch:off:Lid Switch", nil, "subcult display lid open", { locked = true })

sub.section("Mouse")
sub.bind("SUPER + mouse:272", "Move window", hl.dsp.window.drag(), { mouse = true })
sub.bind("SUPER + mouse:273", "Resize window", hl.dsp.window.resize(), { mouse = true })
sub.bind("SUPER + mouse_down", "Next workspace", hl.dsp.focus({ workspace = "m+1" }))
sub.bind("SUPER + mouse_up", "Previous workspace", hl.dsp.focus({ workspace = "m-1" }))

-- The bar's panels, also without the bar's icon in reach.
sub.section("Panels and notifications")
sub.bind("SUPER + CTRL + A", "Audio", shell_key("panel-audio"))
sub.bind("SUPER + CTRL + B", "Bluetooth", shell_key("panel-bluetooth"))
sub.bind("SUPER + CTRL + D", "Display", shell_key("panel-display"))
sub.bind("SUPER + CTRL + N", "Network", shell_key("panel-network"))
sub.bind("SUPER + CTRL + P", "Battery and power", shell_key("panel-battery"))
-- xkbcommon names this key in lower case only.
sub.bind("SUPER + comma", "Dismiss the newest notification", shell_key("notification-dismiss"))
sub.bind("SUPER + SHIFT + comma", "Dismiss all notifications", shell_key("notification-dismiss-all"))
sub.bind("SUPER + SHIFT + ALT + comma", "Notification history", shell_key("panel-notifications"))
sub.bind("SUPER + CTRL + ALT + comma", "Do not disturb, on or off", shell_key("notification-dnd"))

-- Captures, on Omarchy's keys (ADR 0056). A screenshot goes to Pictures and
-- the clipboard; its notification opens satty to annotate. A second
-- Alt+Print stops the recording.
sub.section("Capture")
sub.bind("PRINT", "Screenshot of a region, window or display", "subcult capture screenshot")
sub.bind("SHIFT + PRINT", "Screenshot of a window", "subcult capture screenshot window")
sub.bind("CTRL + PRINT", "Screenshot of the display", "subcult capture screenshot output")
sub.bind("ALT + PRINT", "Start or stop screen recording", "subcult capture recording")
sub.bind("ALT + SHIFT + PRINT", "Start or stop screen recording with audio", "subcult capture recording --audio")

sub.section("System")
sub.bind("SUPER + CTRL + L", "Lock", "subcult lock")
-- The power button locks. logind is told to leave a short press alone
-- (default/system/logind-power-key.conf); without the `locked` flag the
-- key does nothing at the lock screen, and holding it still powers off.
sub.bind("XF86PowerOff", "Lock", "subcult lock")
-- Leave the session cleanly through uwsm (ADR 0031).
sub.bind("SUPER + SHIFT + ESCAPE", "Log out", "uwsm stop")

-- Media keys. Volume changes show the OSD by themselves (the shell watches
-- PipeWire); the shell sets the brightness and shows the new level, and
-- sends the player keys to the player its media widget shows.
sub.section("Media")
sub.bind("XF86AudioRaiseVolume", "Volume up", "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+", { locked = true, repeating = true })
sub.bind("XF86AudioLowerVolume", "Volume down", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", { locked = true, repeating = true })
sub.bind("XF86AudioMute", "Mute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", { locked = true })
sub.bind("XF86AudioMicMute", "Mute microphone", "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle", { locked = true })
sub.bind("XF86AudioPlay", "Play or pause", shell_key("media-play"), { locked = true })
sub.bind("XF86AudioPause", "Play or pause", shell_key("media-play"), { locked = true })
sub.bind("XF86AudioNext", "Next track", shell_key("media-next"), { locked = true })
sub.bind("XF86AudioPrev", "Previous track", shell_key("media-previous"), { locked = true })
sub.bind("XF86MonBrightnessUp", "Brightness up", shell_key("brightness-up"), { locked = true, repeating = true })
sub.bind("XF86MonBrightnessDown", "Brightness down", shell_key("brightness-down"), { locked = true, repeating = true })
-- Caps Lock shows its new state in the OSD. The key stays with the apps;
-- the shell reads the keyboard LED after the release.
sub.bind("Caps_Lock", "Caps Lock indicator", shell_key("capslock"),
  { release = true, transparent = true, ignore_mods = true, non_consuming = true, locked = true })
