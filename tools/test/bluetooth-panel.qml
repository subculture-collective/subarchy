import QtQuick
import QtQuick.Window
import Quickshell
import Quickshell.Io
import TestBluetooth
import "widgets/bluetooth"

ShellRoot {
  id: test
  property int step: 0
  readonly property var panel: holder.item
  function check(value, message) {
    if (!value) { console.error("FAIL: " + message); Qt.exit(1) }
  }
  function find(item, name) {
    if (item.objectName === name) return item
    for (const child of item.children || []) {
      const found = find(child, name)
      if (found) return found
    }
    return null
  }
  property var fixtures: ({})
  property var focused: null
  function findAll(item, name, out) {
    if (item.objectName === name) out.push(item)
    for (const child of item.children || []) findAll(child, name, out)
    return out
  }
  // Nearby rows as drawn, top to bottom.
  function rows() { return findAll(test.panel, "pairDevice", []).sort((a, b) => a.parent.y - b.parent.y) }
  function names() { return rows().map(b => b.Accessible.name.replace("Pair and trust ", "")).join(", ") }
  function row(name) { return rows().find(b => b.Accessible.name === "Pair and trust " + name) }
  function capture(name, next) {
    test.step = -1
    test.check(test.panel.grabToImage(result => {
      test.check(result.saveToFile(Quickshell.env("BT_PANEL_TEST") + "/" + name), "preview was not saved")
      next()
    }), "preview did not start")
  }
  Window {
    visible: true
    width: 360
    height: 660
    color: "#100b19"
    Loader { id: holder; x: 20; y: 20; sourceComponent: Component { Panel {} } }
  }
  FileView {
    id: stopped
    path: Quickshell.env("BT_PANEL_TEST") + "/stopped"
    watchChanges: true
    blockLoading: true
    onFileChanged: reload()
  }
  Timer {
    interval: 50
    running: true
    repeat: true
    onTriggered: {
      if (test.step === 12) {
        if (stopped.text().trim().split("\n").length < 2) return
        console.log("PASS: Bluetooth panel search, confirmation, PIN, cancel and cleanup")
        Qt.quit()
        return
      }
      const panel = test.panel
      const agent = panel.pairing
      const adapter = Bluetooth.defaultAdapter
      switch (test.step) {
      case 0:
        if (!agent.ready) return
        test.find(panel, "searchDevices").clicked()
        test.check(adapter.discovering && panel.searching, "search did not start")
        test.step++
        break
      case 1: case 4: case 7: {
        const pair = test.find(panel, "pairDevice")
        if (!pair) return
        pair.clicked()
        test.check(!adapter.discovering && !panel.searching, "our scan was not stopped for pairing")
        test.step++
        break
      }
      case 2:
        if (!agent.request) return
        test.check(agent.request.kind === "confirmation" && agent.request.code === "000123", "confirmation not shown")
        test.capture("confirmation.png", () => {
          test.find(panel, "acceptPairing").clicked()
          test.step = 3
        })
        break
      case 3:
        if (agent.busy) return
        test.check(agent.message === "Paired and trusted.", "confirmation did not finish")
        adapter.discovering = true // another client already owns a scan
        test.find(panel, "searchDevices").clicked()
        test.find(panel, "searchDevices").clicked()
        test.check(adapter.discovering, "stopped another client's scan")
        adapter.discovering = false
        test.find(panel, "searchDevices").clicked()
        test.step++
        break
      case 5:
        if (!agent.request) return
        test.check(agent.request.kind === "pin", "PIN prompt not shown")
        test.find(panel, "pairingCode").text = "fixture-pin"
        test.capture("pin-entry.png", () => {
          test.find(panel, "acceptPairing").clicked()
          test.step = 6
        })
        break
      case 6:
        if (agent.busy) return
        test.check(agent.message === "Paired and trusted.", "PIN response did not finish")
        test.check(test.find(panel, "pairingCode").text === "", "PIN retained after reply")
        test.find(panel, "searchDevices").clicked()
        test.step++
        break
      case 8:
        if (!agent.request) return
        test.check(agent.request.kind === "authorization", "authorization prompt not shown")
        test.find(panel, "cancelPairing").clicked()
        test.step++
        break
      case 9:
        if (agent.busy) return
        test.check(agent.message === "Pairing canceled.", "cancel was not reported")
        test.fixtures = {
          speaker: Bluetooth.make("Speaker", "00:00:00:00:00:01"), alpha: Bluetooth.make("Alpha", "00:00:00:00:00:04"),
          budsA: Bluetooth.make("Buds", "00:00:00:00:00:02"), budsB: Bluetooth.make("Buds", "00:00:00:00:00:03")
        }
        adapter.devices.values = [test.fixtures.speaker, test.fixtures.budsB, test.fixtures.budsA]
        test.find(panel, "searchDevices").clicked()
        test.step = 20
        break
      case 20:
        test.check(test.names() === "Speaker, Buds (00:00:00:00:00:03), Buds (00:00:00:00:00:02)", "rows: " + test.names())
        test.focused = test.row("Buds (00:00:00:00:00:02)")
        test.focused.forceActiveFocus()
        test.check(test.focused.activeFocus, "the row took no focus")
        test.capture("same-names.png", () => {
          // A repeated event, and a new device that sorts first by name.
          const f = test.fixtures
          adapter.devices.values = [f.speaker, f.budsB, f.budsA, f.budsA, f.alpha]
          test.step = 21
        })
        break
      case 21:
        test.check(test.names() === "Speaker, Buds (00:00:00:00:00:03), Buds (00:00:00:00:00:02), Alpha", "rows after discovery: " + test.names())
        test.check(test.focused.activeFocus, "discovery took the focus")
        adapter.devices.values = [test.fixtures.alpha, test.fixtures.budsA, test.fixtures.speaker, test.fixtures.budsB]
        test.step++
        break
      case 22:
        test.check(test.row("Buds (00:00:00:00:00:02)") === test.focused && test.focused.activeFocus, "reordering replaced the focused row")
        adapter.devices.values = [test.fixtures.alpha, test.fixtures.budsA, test.fixtures.budsB]
        test.step++
        break
      case 23:
        test.check(test.focused.activeFocus, "removing another device took the focus")
        adapter.devices.values = [test.fixtures.alpha, test.fixtures.budsB]
        test.step++
        break
      case 24:
        test.check(test.names() === "Alpha, Buds", "rows after removal: " + test.names())
        test.check(test.rows().every(b => !b.activeFocus), "focus moved to another device's button")
        adapter.devices.values = [test.fixtures.alpha, test.fixtures.budsB, test.fixtures.budsA]
        test.step++
        break
      case 25:
        test.row("Buds (00:00:00:00:00:03)").clicked()
        test.check(agent.deviceName === "Buds (00:00:00:00:00:03)", "pairing names " + agent.deviceName)
        test.step++
        break
      case 26:
        if (agent.busy) return
        test.check(agent.message === "Could not pair /org/bluez/hci0/dev_00_00_00_00_00_03", "wrong target: " + agent.message)
        test.find(panel, "searchDevices").clicked()
        test.step++
        break
      case 27:
        test.check(test.names() === "Alpha, Buds (00:00:00:00:00:03), Buds (00:00:00:00:00:02)", "rows after a failed pairing: " + test.names())
        panel.stopSearch()
        adapter.devices.values = [Bluetooth.device]
        adapter.enabled = false
        test.step = 10
        break
      case 10:
        if (agent.ready) return
        test.check(!agent.busy && agent.request === null, "helper state survived closing")
        adapter.enabled = true
        test.step++
        break
      case 11:
        if (!agent.ready) return
        test.find(panel, "searchDevices").clicked()
        test.check(adapter.discovering, "final search did not start")
        holder.active = false
        test.check(!adapter.discovering, "closing the panel left its scan running")
        test.step++
      }
    }
  }
  Timer {
    interval: 10000
    running: true
    onTriggered: { console.error("FAIL: Bluetooth panel timed out at step " + test.step); Qt.exit(1) }
  }
}
