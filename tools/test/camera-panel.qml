import QtQuick
import QtQuick.Window
import QtTest
import Quickshell
import Quickshell.Io
import qs.Commons
import "widgets/camera" as Camera

// Drives the real camera panel (tools/test/camera-panel-test.sh).
ShellRoot {
  id: test
  property int phase: 0
  property int ticks: 0
  readonly property var panel: holder.item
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
  function status() { return find(panel, "status").text }
  function slider(id) { return find(find(panel, "control_" + id), "editor").item }
  function capture(name, next) {
    phase = -1
    check(panel.grabToImage(result => {
      check(result.saveToFile(Quickshell.env("CAMERA_PANEL_TEST") + "/" + name), "capture failed")
      phase = next
    }), "capture did not start")
  }
  Window {
    visible: true
    width: 420
    height: 480
    color: Theme.base
    Loader { id: holder; x: 20; y: 20; sourceComponent: Component { Camera.Panel {} } }
  }
  // Whether the stub helper is still there.
  Process {
    id: alive
    command: ["sh", "-c", "kill -0 $(cat \"$CAMERA_PANEL_TEST/started\")"]
    stderr: StdioCollector {}
    onExited: (code) => test.phase = code === 0 ? 9 : 10
  }
  Timer {
    interval: 50; running: true; repeat: true
    onTriggered: {
      test.check(++test.ticks < 400, "timed out at phase " + test.phase)
      const panel = test.panel
      switch (test.phase) {
      case 0:
        if (!panel.view.listed) return
        test.check(test.status() === "Choose a camera to adjust it.", "status: " + test.status())
        test.check(panel.view.controls.length === 0, "controls before a choice")
        test.check(test.find(panel, "camera_/dev/video4").label === "Desk Webcam (video4)", "two of a kind look alike")
        test.capture("choose.png", 1)
        break
      case 1:
        test.find(panel, "camera_/dev/video0").picked()
        test.phase = 2
        break
      case 2: {
        if (panel.view.path !== "/dev/video0") return
        test.check(!test.find(panel, "control_3").enabled, "an inactive control can be changed")
        test.check(test.status() === "", "status: " + test.status())
        const s = test.slider(1)
        s.forceActiveFocus()
        input.keyClick(Qt.Key_Right)
        test.phase = 3
        break
      }
      case 3: {
        const s = test.slider(1)
        if (s.control.value !== 13) return
        test.check(s.activeFocus && s.value === 13, "the slider lost the focus after a step")
        test.capture("controls.png", 4)
        break
      }
      case 4: {
        // Dragged to the end: the stub refuses 64.
        const area = test.find(test.slider(1), "drag")
        input.mousePress(area, area.width / 2, area.height / 2)
        input.mouseMove(area, area.width - 1, area.height / 2)
        test.check(test.slider(1).value === 64, "drag: " + test.slider(1).value)
        input.mouseRelease(area, area.width - 1, area.height / 2)
        test.find(test.find(panel, "control_2"), "choice_0").picked()
        test.phase = 5
        break
      }
      case 5:
        if (test.find(panel, "control_3").enabled === false) return
        test.check(test.slider(1).value === 13, "a refused value stayed: " + test.slider(1).value)
        test.find(panel, "reset").picked()
        test.phase = 6
        break
      case 6:
        if (panel.view.controls[0].value !== 0) return
        test.check(!test.find(panel, "reset").enabled, "reset offered at the defaults")
        test.find(panel, "camera_/dev/video2").picked()
        test.phase = 7
        break
      case 7:
        if (test.status() !== "Access to the camera was denied.") return
        test.check(panel.view.controls.length === 0 && !test.find(panel, "reset").visible, "controls of a denied camera")
        test.capture("denied.png", 8)
        break
      case 8:
        if (panel.view.cameras.length === 3) {
          if (panel.view.message !== "The camera was disconnected.")
            test.find(panel, "camera_/dev/video4").picked()
          return
        }
        test.check(test.status() === "The camera was disconnected.", "status: " + test.status())
        test.check(test.find(panel, "camera_/dev/video4") === null, "an unplugged camera is still offered")
        holder.active = false
        test.phase = 9
        break
      case 9:
        test.phase = -1
        alive.running = true
        break
      case 10:
        console.log("PASS: camera panel")
        Qt.quit()
        break
      }
    }
  }
}
