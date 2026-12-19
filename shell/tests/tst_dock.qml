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
