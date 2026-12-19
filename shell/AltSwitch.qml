pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Widgets
import qs.Commons
import "AltSwitchModel.js" as Model
import "Commons/HyprDispatch.js" as Dispatch

// Alt-Tab across all workspaces, most recently used first. Hyprland's
// bindings drive it through global shortcuts (next, prev, commit on Alt
// release); they arrive in key order on the shell's own connection, so a
// quick tap cannot commit before the first step. The IPC handler stays for
// tests. It remembers focus from Hyprland's events; the window list is read
// only while switching. A card shows the app's icon, class and title, and a
// click or tap switches to it.
//
// The same list is the window overview of the three-finger swipe
// (default/hypr/gestures.lua): up opens it on the current window, down
// closes it.
PanelWindow { // qmllint disable uncreatable-type
  id: sw

  property var history: []
  property var order: []
  property int index: -1
  readonly property var byAddress: {
    const m = {}
    for (const t of Hyprland.toplevels.values)
      m[t.address] = t
    return m
  }

  visible: index >= 0
  screen: place.screen
  WlrLayershell.namespace: "subcult-altswitch"
  WlrLayershell.layer: WlrLayer.Overlay
  exclusionMode: ExclusionMode.Ignore
  implicitWidth: Math.min(sw.order.length * 168 + Style.spacing, 900)
  implicitHeight: 52 + 2 * Style.spacing
  color: "transparent"

  OverlayScreen {
    id: place
  }

  Connections {
    target: Hyprland
    function onActiveToplevelChanged() {
      if (Hyprland.activeToplevel)
        sw.history = Model.remember(sw.history, Hyprland.activeToplevel.address, 64)
    }
  }

  function step(n) {
    if (sw.index < 0) {
      place.open()
      Hyprland.refreshToplevels()
      // Hyprland's focus history orders the windows the shell has not seen
      // focused, such as everything open before it started.
      sw.order = Model.order(Model.byFocus(Hyprland.toplevels.values), sw.history)
      sw.index = Model.start(sw.order, n)
    } else {
      sw.index = Model.next(sw.order, sw.index, n)
    }
  }

  function commit() {
    if (sw.index < 0)
      return
    if (sw.index < sw.order.length) {
      const d = Dispatch.window(sw.order[sw.index])
      if (d !== "")
        Hyprland.dispatch(d)
    }
    sw.cancel()
  }

  function cancel() {
    sw.index = -1
    sw.order = []
  }

  GlobalShortcut {
    appid: "subcult"
    name: "overview"
    description: "Window overview: open"
    onPressed: {
      if (sw.index < 0)
        sw.step(0)
    }
  }

  GlobalShortcut {
    appid: "subcult"
    name: "overview-close"
    description: "Window overview: close"
    onPressed: sw.cancel()
  }

  // A global-shortcut bind reports the key press and, later, its release.
  // Next and prev step on the press only. The Alt release bind reports a
  // release (or a press, from `hyprctl dispatch` and on Alt's next press),
  // so commit takes either; without an open switcher it does nothing.
  GlobalShortcut {
    appid: "subcult"
    name: "altswitch-next"
    description: "Alt-Tab: next window"
    onPressed: sw.step(1)
  }

  GlobalShortcut {
    appid: "subcult"
    name: "altswitch-prev"
    description: "Alt-Tab: previous window"
    onPressed: sw.step(-1)
  }

  GlobalShortcut {
    appid: "subcult"
    name: "altswitch-commit"
    description: "Alt-Tab: switch to the chosen window"
    onPressed: sw.commit()
    onReleased: sw.commit()
  }

  IpcHandler {
    target: "subcult.altswitch"
    function next(): void { sw.step(1) }
    function prev(): void { sw.step(-1) }
    function commit(): void { sw.commit() }
    function overview(): void {
      if (sw.index < 0)
        sw.step(0)
    }
    function cancel(): void { sw.cancel() }
    // Whether the switcher is open and the window the shell last saw
    // focused, so a test can wait for the shell instead of sleeping.
    function state(): string {
      return JSON.stringify({ open: sw.index >= 0, recent: sw.history.length > 0 ? sw.history[0] : "" })
    }
  }

  Rectangle {
    anchors.fill: parent
    color: Theme.mantle
    border.width: 1
    border.color: Theme.border

    ListView {
      id: list
      anchors.fill: parent
      anchors.margins: Style.spacing
      orientation: ListView.Horizontal
      spacing: Style.spacing
      clip: true
      // More cards than fit scroll under a touchpad or finger.
      boundsBehavior: Flickable.StopAtBounds
      model: sw.order
      currentIndex: sw.index
      highlightFollowsCurrentItem: true
      highlightMoveDuration: 0

      delegate: Rectangle {
        id: card
        required property var modelData
        required property int index
        readonly property var toplevel: sw.byAddress[modelData] || null
        readonly property string appClass: card.toplevel ? Model.appClass(card.toplevel.lastIpcObject, card.toplevel.wayland ? card.toplevel.wayland.appId : "") : ""
        // The app's desktop entry names its icon; without one, an icon
        // theme may still have the class's own name.
        readonly property var entry: card.appClass !== "" ? DesktopEntries.heuristicLookup(card.appClass) : null

        width: 160
        height: 52
        color: index === sw.index ? Theme.selection : Theme.base
        border.width: 1
        border.color: index === sw.index ? Theme.accent : Theme.surface

        MouseArea {
          anchors.fill: parent
          onClicked: {
            sw.index = card.index
            sw.commit()
          }
        }

        IconImage {
          id: icon
          anchors.left: parent.left
          anchors.leftMargin: 6
          anchors.verticalCenter: parent.verticalCenter
          implicitSize: 24
          source: Quickshell.iconPath(card.entry && card.entry.icon ? card.entry.icon : card.appClass, "application-x-executable")
        }

        Column {
          anchors.fill: parent
          anchors.margins: 6
          anchors.leftMargin: 6 + icon.implicitSize + 6
          spacing: 2
          Text {
            width: parent.width
            text: card.appClass
            textFormat: Text.PlainText
            color: Theme.muted
            elide: Text.ElideRight
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize - 1
          }
          Text {
            width: parent.width
            text: card.toplevel ? card.toplevel.title : ""
            textFormat: Text.PlainText
            color: Theme.text
            elide: Text.ElideRight
            maximumLineCount: 2
            wrapMode: Text.Wrap
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize
          }
        }
      }
    }
  }
}
