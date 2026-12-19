pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import Quickshell.Widgets
import qs.Commons
import qs.Ui
import "DockModel.js" as Model
import "LauncherModel.js" as LauncherModel
import "Commons/LayoutModel.js" as LayoutModel

// The optional dock: pinned and running apps along the bottom, left or right
// edge of each output, off until "dock": {"enabled": true} in the bar
// config. shell.qml loads this file only then, so a dock that is off has no
// surface, key or watcher. Windows come and go with the compositor's
// toplevel events; nothing polls. A click focuses the app's last used window
// on whatever workspace it is (again: its next window) or launches the app;
// a middle click launches another, a right click pins or unpins it. The
// global shortcut subcult:dock-focus moves the keyboard to the dock and
// back. A fullscreen window takes the dock off its output, and with it the
// space the dock reserves.
Scope {
  id: dock

  readonly property var screens: Quickshell.screens.filter(s => LayoutModel.isReal(s.name))

  readonly property var items: {
    const loaded = DesktopEntries.applications.values.length > 0
    return Model.items(Config.bar.dock.pins, ToplevelManager.toplevels.values,
      id => loaded ? DesktopEntries.byId(id) : null, appId => loaded ? DesktopEntries.heuristicLookup(appId) : null)
  }
  readonly property var monitors: Hyprland.monitors.values.map(m => ({ name: m.name, description: m.description }))
  readonly property var covered: Model.covered(ToplevelManager.toplevels.values, Hyprland.toplevels.values)
  // Output name to edge, for the outputs that show a dock now.
  readonly property var edges: {
    const out = {}
    for (const s of dock.items.length > 0 ? dock.screens : []) {
      const edge = Model.edgeFor({ name: s.name, description: LayoutModel.describe(s, dock.monitors) }, Config.bar.dock)
      if (edge !== "off" && dock.covered.indexOf(s.name) < 0)
        out[s.name] = edge
    }
    return out
  }
  // The windows by last use.
  property var recent: []

  // The output whose dock has the keyboard ("" for none), the app chosen
  // there, and the window that had the focus before.
  property string keysOn: ""
  property string current: ""
  property var before: null
  readonly property int index: Math.max(0, dock.items.findIndex(i => i.id === dock.current))
  // Whether the compositor has given the dock the keyboard, and the window
  // to focus once the dock has handed it back: Hyprland refuses to focus a
  // window while a layer holds the keyboard exclusively.
  property bool focused: false
  property var pending: null

  onFocusedChanged: {
    if (!dock.focused && dock.pending) {
      dock.pending.activate()
      dock.pending = null
    }
  }

  onEdgesChanged: {
    if (!dock.edges[dock.keysOn])
      dock.keysOn = ""
  }

  Connections {
    target: ToplevelManager
    function onActiveToplevelChanged() {
      if (ToplevelManager.activeToplevel)
        dock.recent = Model.remember(dock.recent, ToplevelManager.activeToplevel, ToplevelManager.toplevels.values)
    }
  }

  function toggleKeys() {
    if (dock.keysOn !== "" || Object.keys(dock.edges).length === 0) {
      dock.keysOn = ""
      return
    }
    Panels.close()
    dock.before = ToplevelManager.activeToplevel
    const item = dock.items.find(i => i.windows.indexOf(dock.before) >= 0) || dock.items[0]
    dock.current = item.id
    dock.keysOn = LayoutModel.pickScreen(Object.keys(dock.edges), Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : "", "")
  }

  function move(step) {
    dock.current = dock.items[LauncherModel.move(dock.index, step, dock.items.length)].id
  }

  function activate(item, another) {
    const keys = dock.keysOn !== ""
    const window = another ? null : Model.target(item.windows, dock.recent, keys ? dock.before : ToplevelManager.activeToplevel)
    dock.keysOn = ""
    if (!window) {
      if (item.launchable)
        Quickshell.execDetached(["uwsm-app", "--", item.id + ".desktop"])
    } else if (dock.focused) {
      dock.pending = window
    } else {
      window.activate()
    }
  }

  function togglePin(item) {
    if (item.launchable)
      Config.setDock("pins", Model.togglePin(Config.bar.dock.pins, item.id))
  }

  GlobalShortcut {
    appid: "subcult"
    name: "dock-focus"
    description: "Move the keyboard to the dock"
    onPressed: dock.toggleKeys()
  }

  IpcHandler {
    target: "subcult.dock"
    function focusKeys(): void { dock.toggleKeys() }
    // Used by the tests: a left, middle or right click on an app.
    function click(id: string, button: string): void {
      const item = dock.items.find(i => i.id === id)
      if (item && button === "right")
        dock.togglePin(item)
      else if (item)
        dock.activate(item, button === "middle")
    }
    function state(): string {
      return JSON.stringify({ edges: dock.edges, keys: dock.keysOn, current: dock.keysOn !== "" ? dock.items[dock.index].id : "",
        items: dock.items.map(i => ({ id: i.id, pinned: i.pinned, windows: i.windows.length })) })
    }
  }

  Variants {
    model: dock.screens
    delegate: PanelWindow { // qmllint disable uncreatable-type
      id: win

      required property var modelData
      readonly property bool keys: dock.keysOn === modelData.name
      screen: modelData

      // The last edge stays while the dock is hidden.
      property string edge: "bottom"
      readonly property string shownEdge: dock.edges[modelData.name] || ""
      readonly property bool vertical: win.edge !== "bottom"
      readonly property int length: dock.items.length * Style.dockSize
      onShownEdgeChanged: {
        if (win.shownEdge !== "")
          win.edge = win.shownEdge
      }

      visible: win.shownEdge !== ""
      WlrLayershell.namespace: "subcult-dock"
      WlrLayershell.keyboardFocus: win.keys ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
      anchors {
        bottom: win.edge === "bottom"
        left: win.edge === "left"
        right: win.edge === "right"
      }
      implicitWidth: win.vertical ? Style.dockSize : Math.min(win.length, modelData.width)
      implicitHeight: win.vertical ? Math.min(win.length, modelData.height - Style.barHeight) : Style.dockSize
      color: Theme.mantle

      // A click outside the dock hands the keyboard back.
      HyprlandFocusGrab {
        active: win.keys && dock.focused
        windows: [win]
        onCleared: dock.keysOn = ""
      }

      Rectangle {
        anchors.fill: parent
        color: "transparent"
        border.width: 1
        border.color: Theme.border
      }

      Item {
        anchors.fill: parent
        focus: true
        readonly property bool active: Window.active
        onActiveChanged: dock.focused = active
        Keys.onPressed: (event) => {
          const item = dock.items[dock.index]
          if (!win.keys || !item)
            return
          event.accepted = true
          if (event.key === Qt.Key_Left || event.key === Qt.Key_Up || event.key === Qt.Key_Backtab)
            dock.move(-1)
          else if (event.key === Qt.Key_Right || event.key === Qt.Key_Down || event.key === Qt.Key_Tab)
            dock.move(1)
          else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space)
            dock.activate(item, event.modifiers & Qt.ShiftModifier)
          else if (event.key === Qt.Key_P)
            dock.togglePin(item)
          else if (event.key === Qt.Key_Escape)
            dock.keysOn = ""
          else
            event.accepted = false
        }

        // More apps than fit scroll.
        ListView {
          anchors.fill: parent
          orientation: win.vertical ? ListView.Vertical : ListView.Horizontal
          boundsBehavior: Flickable.StopAtBounds
          clip: true
          model: dock.items
          currentIndex: win.keys ? dock.index : -1
          highlightMoveDuration: 0

          delegate: Rectangle {
            id: cell
            required property var modelData
            required property int index
            readonly property bool chosen: win.keys && cell.index === dock.index

            width: Style.dockSize
            height: Style.dockSize
            color: cell.chosen || mouse.containsMouse ? Theme.selection : "transparent"
            border.width: cell.chosen ? 1 : 0
            border.color: Theme.accent
            Accessible.role: Accessible.Button
            Accessible.name: cell.modelData.name

            IconImage {
              anchors.centerIn: parent
              implicitSize: Style.dockIconSize
              source: Quickshell.iconPath(cell.modelData.icon, "application-x-executable")
            }

            // One mark per window, three at most.
            Row {
              anchors.horizontalCenter: parent.horizontalCenter
              anchors.bottom: parent.bottom
              anchors.bottomMargin: 4
              spacing: 2
              Repeater {
                model: Math.min(cell.modelData.windows.length, 3)
                delegate: Rectangle {
                  width: 4
                  height: 2
                  color: cell.modelData.windows.indexOf(ToplevelManager.activeToplevel) >= 0 ? Theme.accent : Theme.subtext
                }
              }
            }

            MouseArea {
              id: mouse
              anchors.fill: parent
              hoverEnabled: true
              acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
              onClicked: (m) => {
                if (m.button === Qt.RightButton)
                  dock.togglePin(cell.modelData)
                else
                  dock.activate(cell.modelData, m.button === Qt.MiddleButton)
              }
            }

            Tooltip {
              target: cell
              // Towards the middle of the screen.
              anchor.rect.x: win.edge === "left" ? cell.width + 4 : win.edge === "right" ? -implicitWidth - 4 : 0 // qmllint disable unqualified unresolved-type
              anchor.rect.y: win.vertical ? (cell.height - implicitHeight) / 2 : -implicitHeight - 4 // qmllint disable unqualified unresolved-type
              text: cell.modelData.name
              shown: cell.chosen || mouse.containsMouse
            }
          }
        }
      }
    }
  }
}
