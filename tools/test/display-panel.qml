import QtQuick
import QtQuick.Window
import QtTest
import Quickshell
import qs.Commons
import "widgets/display" as Display

ShellRoot {
  id: test
  property int phase: 0
  property int ticks: 0
  TestCase { id: input; when: false }
  function check(value, message) {
    if (!value) { console.error("FAIL: " + message); Qt.exit(1) }
  }
  function find(item, name) {
    if (item.objectName === name) return item
    for (const child of item.children || []) {
      const result = find(child, name)
      if (result) return result
    }
    return null
  }
  function capture(name, next) {
    phase = -1
    check(frame.grabToImage(result => {
      check(result.saveToFile(Quickshell.env("DISPLAY_PANEL_TEST") + "/" + name), "capture failed")
      next()
    }), "capture did not start")
  }
  // In the area's coordinates: the display moves under the pointer.
  function drag(panel, name, dx, dy) {
    const area = find(panel, "displayArea"), tile = find(panel, name)
    const x = tile.x + tile.width / 2, y = tile.y + tile.height / 2
    input.mousePress(area, x, y)
    for (let i = 1; i <= 4; i++)
      input.mouseMove(area, x + dx * i / 4, y + dy * i / 4)
    input.mouseRelease(area, x + dx, y + dy)
  }
  function places(panel) {
    return panel.edited.map(r => r.x + "," + r.y).join(" ")
  }
  Window {
    visible: true
    width: 520
    height: 420
    color: Theme.mantle
    Rectangle {
      id: frame
      anchors.fill: parent
      color: Theme.mantle
      Loader {
        id: holder
        x: 20; y: 20
        sourceComponent: Component { Display.Panel {} }
      }
    }
  }
  Timer {
    interval: 35; running: true; repeat: true
    onTriggered: {
      test.check(++test.ticks < 600, "timed out at phase " + test.phase)
      const panel = holder.item
      if (!panel) {
        if (test.phase === 9) { console.log("PASS: display panel"); Qt.quit() }
        return
      }
      switch (test.phase) {
      case 0:
        if (panel.edited.length !== 3 || !test.find(panel, "display_eDP-1").activeFocus) return
        test.check(!test.find(panel, "displayPreview").enabled, "Preview offered without a change")
        test.capture("displays.png", () => { test.phase = 1 })
        break
      case 1: {
        // Drag DP-3 above the laptop panel: it snaps to its upper edge.
        const tile = test.find(panel, "display_DP-3"), laptop = test.find(panel, "display_eDP-1")
        test.drag(panel, "display_DP-3", laptop.x - tile.x + 4, -tile.height - 6)
        test.check(test.places(panel) === "0,0 0,-1080 -1080,-200", "drag: " + test.places(panel))
        test.check(tile.activeFocus, "the dragged display is selected")
        test.capture("dragged.png", () => { test.phase = 2 })
        break
      }
      case 2:
        test.find(panel, "displayReset").picked()
        test.check(!panel.changed, "Reset")
        test.find(panel, "display_DP-3").forceActiveFocus()
        input.keyClick(Qt.Key_Up)
        test.check(test.places(panel) === "0,0 0,-1080 -1080,-200", "arrow key: " + test.places(panel))
        input.keyClick(Qt.Key_Right, Qt.ShiftModifier)
        test.check(test.places(panel) === "0,0 20,-1080 -1080,-200", "Shift and arrow key: " + test.places(panel))
        test.phase++
        break
      case 3: {
        test.find(panel, "displayReset").picked()
        const tile = test.find(panel, "display_DP-3"), laptop = test.find(panel, "display_eDP-1")
        test.drag(panel, "display_DP-3", laptop.x - tile.x + 4, -tile.height - 6)
        test.find(panel, "displayPreview").forceActiveFocus()
        input.keyClick(Qt.Key_Space)
        test.phase++
        break
      }
      case 4:
        if (panel.seconds === 0 || !test.find(panel, "displayRevert").activeFocus) return
        test.check(test.find(panel, "displayKeep").visible, "Keep hidden")
        test.capture("previewing.png", () => {
          input.keyClick(Qt.Key_Space)
          test.phase = 5
        })
        break
      case 5:
        if (panel.previewing || panel.changed) return
        test.check(test.find(panel, "displayMessage").text === "The old arrangement is back.", "revert message: " + panel.message)
        test.capture("reverted.png", () => {
          test.find(panel, "display_DP-4").forceActiveFocus()
          input.keyClick(Qt.Key_Right)
          test.phase = 6
        })
        break
      case 6:
        if (!panel.changed) return
        test.find(panel, "displayPreview").picked()
        test.phase++
        break
      case 7:
        if (panel.seconds === 0) return
        test.find(panel, "displayKeep").picked()
        test.phase++
        break
      case 8:
        if (panel.previewing || panel.message !== "Saved as arranged-1." || panel.changed) return
        test.find(panel, "display_DP-3").forceActiveFocus()
        input.keyClick(Qt.Key_Up)
        test.find(panel, "displayPreview").picked()
        test.phase = 10
        break
      case 10:
        if (panel.seconds === 0) return
        holder.active = false
        test.phase = 9
        break
      }
    }
  }
}
