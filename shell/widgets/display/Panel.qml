pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui
import "../battery" as Battery
import "Model.js" as Model

// The connected displays to scale: drag one, or move it with the arrow
// keys, then preview. `subcult display preview` applies the arrangement and
// takes it back by itself unless Keep is pressed in time. It has a session
// of its own (setsid), so closing this panel or losing the shell closes its
// stdin, which restores the old arrangement.
PanelBase {
  id: panel

  property var profile: null
  // The arrangement on screen and the one being edited.
  readonly property var current: Model.rects(panel.profile)
  property var edited: []
  property int selected: 0
  readonly property bool changed: !Model.same(panel.current, panel.edited)
  property int seconds: 0
  readonly property bool previewing: preview.running
  property string message: ""
  property bool failed: false

  implicitWidth: 480
  implicitHeight: column.implicitHeight

  Component.onCompleted: layout.running = true

  function select(i) {
    panel.selected = i
    const tile = tiles.itemAt(i)
    if (tile)
      tile.forceActiveFocus()
  }

  function edit(list) {
    panel.edited = list
    panel.message = ""
  }

  function say(text, error) {
    panel.message = text
    panel.failed = error
  }

  function start() {
    panel.say("", false)
    preview.running = true
  }

  function answer(word) {
    preview.write(word + "\n")
  }

  Process {
    id: layout
    command: ["subcult", "display", "layout"]
    stdout: StdioCollector {
      onStreamFinished: {
        panel.profile = Model.parse(text)
        panel.edited = panel.current
        if (!panel.profile)
          panel.say("Could not read the connected displays.", true)
        Qt.callLater(() => panel.select(Math.min(panel.selected, Math.max(0, panel.current.length - 1))))
      }
    }
  }

  Process {
    id: preview
    command: ["setsid", "--fork", "--wait", "subcult", "display", "preview"]
    stdinEnabled: true
    onStarted: write(JSON.stringify(Model.moved(panel.profile, panel.edited)) + "\n")
    stdout: SplitParser {
      onRead: (line) => {
        const r = Model.reply(line)
        if (!r)
          return
        panel.seconds = r.seconds
        panel.say(r.message, false)
        // Not Keep: a second press of the key that started the preview must
        // not confirm it.
        if (r.seconds > 0)
          Qt.callLater(() => revert.forceActiveFocus())
      }
    }
    stderr: SplitParser { onRead: (line) => panel.say(line, true) }
    onExited: {
      panel.seconds = 0
      layout.running = true
    }
  }

  // Only for the number on screen; the command keeps the real time.
  Timer {
    interval: 1000
    repeat: true
    running: panel.seconds > 1
    onTriggered: panel.seconds--
  }

  Connections {
    target: Quickshell
    function onScreensChanged() {
      if (!panel.previewing)
        layout.running = true
    }
  }

  Column {
    id: column
    width: panel.width
    spacing: Style.spacing

    Text {
      text: "Displays"
      color: Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
      font.bold: true
    }

    Rectangle {
      id: area
      objectName: "displayArea"
      readonly property var view: Model.view(panel.edited, width, height)
      width: parent.width
      height: 220
      color: Theme.base
      border.width: 1
      border.color: Theme.surface
      clip: true

      Repeater {
        id: tiles
        model: panel.edited.length
        delegate: Rectangle {
          id: tile
          required property int index
          readonly property var display: panel.edited[index] || ({ name: "", description: "", x: 0, y: 0, w: 0, h: 0 })
          readonly property bool chosen: panel.selected === index
          objectName: "display_" + display.name
          x: area.view.x + area.view.zoom * display.x
          y: area.view.y + area.view.zoom * display.y
          z: chosen ? 1 : 0
          width: area.view.zoom * display.w
          height: area.view.zoom * display.h
          color: chosen ? Theme.selection : Theme.surface
          border.width: activeFocus ? 2 : 1
          border.color: activeFocus ? Theme.accent : Theme.border
          enabled: !panel.previewing
          activeFocusOnTab: true
          onActiveFocusChanged: if (activeFocus) panel.selected = index
          Accessible.role: Accessible.Button
          Accessible.name: display.name ? Model.describe(display) : ""
          Accessible.description: "Arrow keys move it to another side; with Shift they slide it"
          Keys.onPressed: (event) => {
            const dx = event.key === Qt.Key_Left ? -1 : event.key === Qt.Key_Right ? 1 : 0
            const dy = event.key === Qt.Key_Up ? -1 : event.key === Qt.Key_Down ? 1 : 0
            if (dx === 0 && dy === 0)
              return
            event.accepted = true
            panel.edit(event.modifiers & Qt.ShiftModifier
              ? Model.drop(panel.edited, index, display.x + 20 * dx, display.y + 20 * dy, 0)
              : Model.hop(panel.edited, index, dx, dy))
          }

          Text {
            anchors.centerIn: parent
            width: parent.width - 8
            horizontalAlignment: Text.AlignHCenter
            text: tile.display.name
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: Theme.text
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize
          }

          MouseArea {
            id: mouse
            property point grip
            anchors.fill: parent
            preventStealing: true
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            onPressed: (event) => {
              tile.forceActiveFocus()
              grip = Qt.point(event.x, event.y)
            }
            onPositionChanged: (event) => {
              tile.x += event.x - grip.x
              tile.y += event.y - grip.y
            }
            onReleased: {
              const v = area.view
              const x = (tile.x - v.x) / v.zoom, y = (tile.y - v.y) / v.zoom
              // Dragging replaced the bindings; the drop puts them back.
              tile.x = Qt.binding(() => area.view.x + area.view.zoom * tile.display.x)
              tile.y = Qt.binding(() => area.view.y + area.view.zoom * tile.display.y)
              if (x !== tile.display.x || y !== tile.display.y)
                panel.edit(Model.drop(panel.edited, tile.index, x, y, 8 / v.zoom))
            }
          }
        }
      }
    }

    Text {
      readonly property var display: panel.edited[panel.selected]
      objectName: "displayDetails"
      width: parent.width
      text: display ? Model.describe(display) + "\n" + display.description : ""
      textFormat: Text.PlainText
      elide: Text.ElideRight
      color: Theme.text
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize
    }

    Text {
      width: parent.width
      text: panel.current.length === 1 ? "Connect another display to arrange them."
        : "Drag a display, or choose one with Tab and move it with the arrow keys. Shift and an arrow key slide it along the edge."
      wrapMode: Text.Wrap
      color: Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
    }

    Row {
      visible: !panel.previewing
      spacing: 6
      Battery.Choice {
        objectName: "displayPreview"
        label: "Preview"
        checkable: false
        enabled: panel.changed
        onPicked: panel.start()
      }
      Battery.Choice {
        objectName: "displayReset"
        label: "Reset"
        checkable: false
        enabled: panel.changed
        onPicked: panel.edit(panel.current)
      }
    }

    Row {
      visible: panel.previewing
      spacing: 6
      Battery.Choice {
        objectName: "displayKeep"
        label: "Keep"
        checkable: false
        enabled: panel.seconds > 0
        onPicked: panel.answer("keep")
      }
      Battery.Choice {
        id: revert
        objectName: "displayRevert"
        label: "Revert"
        checkable: false
        onPicked: panel.answer("cancel")
      }
      Text {
        anchors.verticalCenter: parent.verticalCenter
        visible: panel.seconds > 0
        text: "Reverts in " + panel.seconds + " s"
        color: Theme.warning
        font.family: Style.uiFontFamily
        font.pixelSize: Style.fontSize
      }
    }

    Text {
      objectName: "displayMessage"
      visible: text !== ""
      width: parent.width
      text: panel.message
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
      color: panel.failed ? Theme.warning : Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize
    }
  }
}
