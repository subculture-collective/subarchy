import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.Commons
import qs.services
import "Commons/LayoutModel.js" as LayoutModel

// Subarchy's shell (ADR 0034, shell and look design). One bar and one
// background per output; outputs that come and go get and lose theirs.
// Hyprland's FALLBACK output (shown when no monitor is connected) gets
// neither.
ShellRoot {
  id: shell

  readonly property var screens: Quickshell.screens.filter(s => LayoutModel.isReal(s.name))

  Variants {
    id: bars
    model: shell.screens
    delegate: Bar {}
  }

  Variants {
    model: shell.screens
    delegate: Background {}
  }

  NotificationPopups {}

  PanelOverlay { id: panelOverlay }

  Osd {
    id: osd
  }

  PolkitDialog {}

  AltSwitch {}

  Launcher {
    id: launcher
  }

  ShellKeys {
    togglePanel: id => shell.togglePanel(id)
  }

  // A widget's panel, on the focused output when its bar has the widget.
  function togglePanel(id) {
    const focused = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : ""
    const order = bars.instances.slice().sort((a, b) => (b.screen.name === focused) - (a.screen.name === focused))
    // The panel may be open from another output's bar: the key closes it.
    if (Panels.host && Panels.host.widgetId === id) {
      Panels.close()
      return
    }
    for (const b of order) {
      const h = (b as Bar).hostFor(id)
      if (h) {
        launcher.hide()
        Panels.toggle(h)
        return
      }
    }
  }

  // Off by default: nothing of the dock exists until the config enables it.
  LazyLoader {
    id: dockLoader
    active: !!Config.bar.dock && Config.bar.dock.enabled === true
    Dock {}
  }

  // Battery alerts: a singleton with nothing to show; referenced here so
  // it exists for the session.
  readonly property bool alertsReady: Alerts.state !== null
  // Motion: the setting and the power source, pushed to the compositor on
  // change; referenced here so it runs for the session.
  readonly property bool motionReady: Motion.mode !== ""
  // Compositor capture sessions (the screen mark): referenced here so the
  // count runs from shell start, for bars created later too.
  readonly property bool screencastsReady: Screencasts.count >= 0

  IpcHandler {
    target: "subcult.shell"

    // Used by the tests: keep-awake on or off.
    function keepAwake(on: bool): void {
      KeepAwake.enabled = on
    }

    // Used by the tests: open a widget's panel ("subcult.audio") or close
    // the open one ("close").
    function panel(id: string): void {
      if (id === "close") {
        Panels.close()
        return
      }
      shell.togglePanel(id)
    }

    // Used by the tests: a loaded widget's property, as text ("" when the
    // widget or property is not there).
    function widgetProperty(id: string, name: string): string {
      for (const b of bars.instances) {
        const h = (b as Bar).hostFor(id)
        if (h && h.widgetItem && h.widgetItem[name] !== undefined)
          return String(h.widgetItem[name])
      }
      return ""
    }

    // Used by the tests: which outputs have a bar, the power state, and the
    // interval each widget timer runs at right now.
    function status(): string {
      return JSON.stringify({
        bars: bars.instances.map(b => b.screen.name),
        widgets: Object.keys(WidgetIndex.widgets).length,
        loaded: bars.instances.reduce((acc, b) => { acc[b.screen.name] = (b as Bar).loadedIds(); return acc }, {}),
        shown: bars.instances.reduce((acc, b) => { acc[b.screen.name] = (b as Bar).shownIds(); return acc }, {}),
        keepAwake: KeepAwake.enabled,
        onBattery: Power.onBattery,
        motion: Motion.enabled,
        motionMode: Motion.mode,
        popups: Notifications.popups.length,
        unread: Notifications.unread,
        history: Notifications.history.slice(0, 5).map(e => ({ id: e.id, summary: e.summary, body: e.body, appName: e.appName })),
        osd: osd.kind,
        panel: Panels.host ? Panels.host.widgetId : "",
        panelLayout: Panels.host ? panelOverlay.layoutState : null,

        workspaceLabels: Object.keys(Workspaces.names).reduce((acc, id) => { acc[id] = Workspaces.label(Number(id)); return acc }, {}),
        launcher: launcher.open,
        dock: dockLoader.item !== null,
        intervals: Power.report()
      })
    }
  }
}
