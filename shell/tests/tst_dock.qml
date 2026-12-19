import QtQuick
import QtTest

import "../DockModel.js" as Model
import "../Commons/ConfigModel.js" as ConfigModel

TestCase {
  name: "Dock"

  readonly property var entries: ({
    "firefox": { id: "firefox", name: "Firefox", icon: "firefox" },
    "org.kde.dolphin": { id: "org.kde.dolphin", name: "Dolphin", icon: "system-file-manager" }
  })

  function byId(id) {
    return entries[id] || null
  }

  // Quickshell's heuristic lookup also matches by case or window class.
  function lookup(appId) {
    return entries[appId.toLowerCase()] || (appId === "dolphin" ? entries["org.kde.dolphin"] : null)
  }

  function items(pins, windows) {
    return Model.items(pins, windows, byId, lookup)
  }

  function test_pins() {
    compare(Model.pins(["a.desktop", "b", "a", "", 3, null]), ["a", "b"])
    compare(Model.pins(undefined), [])
    compare(Model.pins("a"), [])
  }

  function test_pinsShowWithoutWindows() {
    const out = items(["org.kde.dolphin", "firefox"], [])
    compare(out.map(i => i.id), ["org.kde.dolphin", "firefox"], "in the pins' own order")
    verify(out.every(i => i.pinned && i.launchable && i.windows.length === 0))
    compare(out[0].icon, "system-file-manager")
  }

  function test_uninstalledPinIsLeftOut() {
    compare(items(["gone", "firefox"], []).map(i => i.id), ["firefox"])
  }

  function test_windowsOfOneAppShareAnItem() {
    const windows = [{ appId: "firefox" }, { appId: "dolphin" }, { appId: "Firefox" }]
    const out = items([], windows)
    compare(out.map(i => i.id), ["firefox", "org.kde.dolphin"])
    compare(out[0].windows.length, 2)
    verify(out[0].windows[1] === windows[2])
    verify(!out[0].pinned)
  }

  // Opening and closing a pinned app moves nothing; a window adds an item
  // only for an app that has none.
  function test_pinsAreIndependentOfRunning() {
    const pins = ["firefox", "org.kde.dolphin"]
    const running = items(pins, [{ appId: "dolphin" }, { appId: "foot" }, { appId: "firefox" }])
    compare(running.map(i => i.id), ["firefox", "org.kde.dolphin", "foot"])
    compare(running.map(i => i.pinned), [true, true, false])
    compare(items(pins, []).map(i => i.id), pins)
  }

  function test_appWithoutDesktopEntry() {
    const out = items([], [{ appId: "my-tool" }, { appId: "" }, null])
    compare(out.length, 1, "a window that has no app id yet is not shown")
    compare(out[0].name, "my-tool")
    verify(!out[0].launchable)
  }

  function test_target() {
    const a = { n: "a" }, b = { n: "b" }, c = { n: "c" }, other = { n: "other" }
    verify(Model.target([], [], null) === null, "nothing open: launch")
    verify(Model.target([a, b, c], [other, c, a], other) === c, "the app's window used last")
    verify(Model.target([a, b], [], null) === a, "none used yet: the first")
    verify(Model.target([a, b, c], [b, a], b) === c, "the app has the focus: its next window")
    verify(Model.target([a, b, c], [c], c) === a, "and around")
    verify(Model.target([a], [a], a) === a)
  }

  function test_remember() {
    const a = { n: "a" }, b = { n: "b" }, closed = { n: "closed" }
    const out = Model.remember([a, closed, b], b, [a, b])
    compare(out.length, 2)
    verify(out[0] === b && out[1] === a)
  }

  function test_togglePin() {
    compare(Model.togglePin(["a"], "b"), ["a", "b"])
    compare(Model.togglePin(["a", "b"], "a"), ["b"])
    compare(Model.togglePin(undefined, "a"), ["a"])
  }

  function test_edgeFor() {
    const dp = { name: "DP-3", description: "LG ULTRAGEAR 123" }
    const cfg = { edge: "left", outputs: { "eDP-1": "off", "ultragear": "right", "HDMI-A-1": "top" } }
    compare(Model.edgeFor(dp, undefined), "bottom", "a config from before placement")
    compare(Model.edgeFor(dp, { edge: "left" }), "left")
    compare(Model.edgeFor(dp, cfg), "right", "by part of the monitor's description")
    compare(Model.edgeFor({ name: "eDP-1", description: "" }, cfg), "off")
    compare(Model.edgeFor({ name: "DP-9", description: "" }, cfg), "left", "not named: the general edge")
    compare(Model.edgeFor({ name: "HDMI-A-1", description: "" }, cfg), "left", "the top edge is the bar's")
    compare(Model.edgeFor(dp, { edge: "top" }), "bottom")
    compare(Model.edgeFor(dp, { outputs: { "lg": "right", "DP-3": "left" } }), "left", "the connector wins over a description")
  }

  // A fullscreen window covers its own output, and only while its workspace
  // is the one shown there.
  function test_covered() {
    const game = { fullscreen: true, screens: [{ name: "DP-1" }] }
    const plain = { fullscreen: false, screens: [{ name: "DP-2" }] }
    const on = (w, active, name) => ({ wayland: w, workspace: { active: active, monitor: { name: name } } })
    compare(Model.covered([], []), [])
    compare(Model.covered([plain, game], []), ["DP-1"], "by its screens without Hyprland")
    compare(Model.covered([plain, game], [on(plain, true, "DP-2"), on(game, true, "DP-1")]), ["DP-1"])
    compare(Model.covered([game], [on(game, false, "DP-1")]), [], "its workspace is not shown")
    const moved = { fullscreen: true, screens: [] }
    compare(Model.covered([moved], [on(moved, true, "DP-2")]), ["DP-2"], "its output was unplugged")
    compare(Model.covered([moved], []), [])
  }

  // An upgraded profile knows nothing of the dock: it stays off, and a pin
  // write touches nothing else in the user's file.
  function test_config() {
    const defaults = { layout: { left: ["x"] }, dock: { enabled: false, pins: [] } }
    compare(ConfigModel.parse('{"primary": "DP-3"}', defaults).config.dock, { enabled: false, pins: [] })
    const broken = ConfigModel.parse('{"dock": {"enabled": "yes"}}', defaults)
    compare(broken.config.dock.enabled, false)
    verify(broken.warning.indexOf("dock.enabled") >= 0)
    const user = { primary: "DP-3", dock: { enabled: true }, widgets: { w: { k: 1 } } }
    compare(ConfigModel.withDockSetting(user, "pins", ["a"]),
      { primary: "DP-3", dock: { enabled: true, pins: ["a"] }, widgets: { w: { k: 1 } } })
    compare(ConfigModel.withDockSetting(null, "pins", []), { dock: { pins: [] } })
    compare(user.dock, { enabled: true }, "the input is not changed")
  }
}
