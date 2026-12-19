pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Ui
import "../battery" as Battery
import "Model.js" as Model

// The controls a camera reports: brightness, exposure, focus and so on.
// `subcult camera watch` runs while this panel is open and opens a camera
// only once its name is clicked. Closing the panel ends the helper, which
// releases the camera. Nothing is captured.
PanelBase {
  id: panel

  property var view: Model.initial()

  implicitWidth: 380
  implicitHeight: column.implicitHeight

  function send(request) {
    if (helper.running)
      helper.write(request + "\n")
  }

  function set(control, value) {
    if (!control.inactive && value !== control.value)
      panel.send("set " + control.id + " " + value)
  }

  Process {
    id: helper
    running: true
    command: ["subcult", "camera", "watch"]
    stdinEnabled: true
    stdout: SplitParser { onRead: (line) => panel.view = Model.step(panel.view, line) }
    onExited: panel.view = Object.assign(Model.initial(), {
      listed: true, message: "The camera helper stopped. Reopen the panel to retry."
    })
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: Theme.subtext
    font.family: Style.uiFontFamily
    font.pixelSize: Style.fontSize - 1
  }

  component Slider: Rectangle {
    id: slider
    required property var control
    // The value under the pointer until it is let go; the camera gets one
    // change per drag.
    property int value: control.value
    onControlChanged: value = control.value
    height: 28
    color: "transparent"
    border.width: activeFocus ? 1 : 0
    border.color: Theme.accent
    activeFocusOnTab: true
    Accessible.role: Accessible.Slider
    Accessible.name: control.name
    Keys.onLeftPressed: panel.set(control, Model.clamp(control, control.value - control.step))
    Keys.onRightPressed: panel.set(control, Model.clamp(control, control.value + control.step))
    Rectangle {
      id: track
      anchors.left: parent.left
      anchors.right: number.left
      anchors.margins: 6
      anchors.verticalCenter: parent.verticalCenter
      height: 6
      color: Theme.surface
      Rectangle {
        width: parent.width * Model.fraction(slider.control, slider.value)
        height: parent.height
        color: Theme.accent
      }
      MouseArea {
        objectName: "drag"
        anchors.fill: parent
        anchors.margins: -8
        // Keeps the drag when the panel itself scrolls.
        preventStealing: true
        function move(x) { slider.value = Model.valueAt(slider.control, (x - 8) / track.width) }
        onPressed: (mouse) => { slider.forceActiveFocus(); move(mouse.x) }
        onPositionChanged: (mouse) => move(mouse.x)
        onReleased: panel.set(slider.control, slider.value)
      }
    }
    Label {
      id: number
      anchors.right: parent.right
      anchors.rightMargin: 6
      anchors.verticalCenter: parent.verticalCenter
      width: 52
      horizontalAlignment: Text.AlignRight
      text: slider.value
      color: Theme.text
    }
  }

  Column {
    id: column
    width: panel.implicitWidth
    spacing: 8

    Label { text: "Camera"; font.bold: true }
    Flow {
      width: parent.width
      spacing: 6
      Repeater {
        model: panel.view.cameras
        delegate: Battery.Choice {
          required property var modelData
          objectName: "camera_" + modelData.path
          label: Model.label(modelData, panel.view.cameras)
          active: modelData.path === panel.view.path
          onPicked: panel.send("open " + modelData.path)
        }
      }
    }
    Label {
      objectName: "status"
      visible: text !== ""
      width: parent.width
      wrapMode: Text.Wrap
      color: panel.view.message !== "" ? Theme.warning : Theme.subtext
      text: panel.view.message !== "" ? panel.view.message
        : !panel.view.listed ? "Looking for cameras…"
        : panel.view.cameras.length === 0 ? "No camera connected."
        : panel.view.path === "" ? "Choose a camera to adjust it."
        : panel.view.controls.length === 0 ? "This camera has no controls to adjust." : ""
    }

    Repeater {
      // By count, so a change updates the rows and keeps the focus.
      model: panel.view.controls.length
      delegate: Column {
        id: row
        required property int index
        readonly property var control: panel.view.controls[index] || Model.none
        objectName: "control_" + control.id
        width: column.width
        spacing: 2
        enabled: !control.inactive
        opacity: enabled ? 1 : 0.5
        Label {
          width: parent.width
          elide: Text.ElideRight
          text: row.control.name + (row.control.inactive ? " (not adjustable now)" : "")
        }
        Loader {
          objectName: "editor"
          width: parent.width
          sourceComponent: row.control.type === "integer" ? number : choices
        }
        Component {
          id: number
          Slider { control: row.control }
        }
        Component {
          id: choices
          Flow {
            spacing: 6
            Repeater {
              model: row.control.type === "boolean" ? [{value: 0, name: "Off"}, {value: 1, name: "On"}] : row.control.menu
              delegate: Battery.Choice {
                required property var modelData
                objectName: "choice_" + modelData.value
                label: modelData.name
                active: modelData.value === row.control.value
                onPicked: panel.set(row.control, modelData.value)
              }
            }
          }
        }
      }
    }

    Battery.Choice {
      objectName: "reset"
      visible: panel.view.controls.length > 0
      enabled: Model.changed(panel.view.controls)
      checkable: false
      label: "Reset to defaults"
      onPicked: panel.send("reset")
    }
  }
}
