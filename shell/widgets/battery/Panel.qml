pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import Quickshell.Services.UPower
import qs.Commons
import qs.Ui
import qs.services
import "../dell-power/Model.js" as DellModel
import "Model.js" as Model
import "../../Commons/Glyphs.js" as Glyphs

// Charge, state, time left or to full, rate and health of the laptop
// battery, the charge used over the last sleeps, and the power profile with
// a switch. UPower and power-profiles-daemon push changes; health and
// sleeps are read once, when the panel opens (UPower gives no health for
// the display device). Nothing polls.
PanelBase {
  id: panel

  readonly property var device: UPower.displayDevice
  readonly property int percent: device ? Model.percent(device.percentage) : 0
  readonly property int deviceState: device ? Number(device.state) : 0
  readonly property string remaining: device ? Model.remainingText(deviceState, device.timeToEmpty, device.timeToFull) : ""
  readonly property string rate: device ? Model.rateText(device.changeRate, deviceState) : ""
  // From `subcult battery --json`; null until it has answered.
  property var report: null
  property string historyError: ""
  readonly property string health: Model.healthText(report)
  readonly property string current: PowerProfiles.profile === PowerProfile.PowerSaver ? "power-saver"
    : PowerProfiles.profile === PowerProfile.Performance ? "performance" : "balanced"

  readonly property bool dell: DellModel.visible(DellPower.report)
  property string saveError: ""

  implicitWidth: 340
  implicitHeight: column.implicitHeight

  Component.onCompleted: DellPower.refresh()

  function setDisplay(key, value) {
    panel.saveError = panel.shell.config && panel.shell.config.set(key, value)
      ? "" : "Could not save the display setting. Check the bar configuration file."
  }

  function select(id) {
    PowerProfiles.profile = id === "power-saver" ? PowerProfile.PowerSaver : id === "performance" ? PowerProfile.Performance : PowerProfile.Balanced
  }

  Process {
    id: query
    running: true
    command: ["subcult", "battery", "--json"]
    stdout: StdioCollector {
      onStreamFinished: {
        panel.report = Model.report(text)
        if (!panel.report)
          panel.historyError = "Could not read the battery's health and sleep history."
      }
    }
  }

  Process {
    id: clear
    command: ["subcult", "battery", "clear"]
    onExited: (code) => {
      panel.historyError = code === 0 ? "" : "Could not clear the sleep history."
      query.running = true
    }
  }

  Column {
    id: column
    width: panel.implicitWidth
    spacing: 8

    Row {
      visible: Model.visible(panel.device)
      spacing: 10
      Text {
        anchors.verticalCenter: parent.verticalCenter
        text: Glyphs.battery(panel.percent, panel.deviceState === Model.CHARGING)
        color: panel.percent <= 10 && panel.deviceState !== Model.CHARGING ? Theme.error : Theme.text
        font.family: Style.fontFamily
        font.pixelSize: Style.fontSize + 14
      }
      Column {
        anchors.verticalCenter: parent.verticalCenter
        Text {
          text: panel.percent + " %"
          color: Theme.text
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize + 8
          font.bold: true
        }
        Text {
          text: Model.stateText(panel.deviceState) + (panel.remaining ? ", " + panel.remaining : "")
          color: Theme.subtext
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize
        }
      }
    }

    Text {
      visible: Model.visible(panel.device) && text !== ""
      text: [panel.rate, panel.health].filter(s => s !== "").join("   ")
      color: Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
    }

    Column {
      visible: Model.visible(panel.device)
      width: parent.width
      spacing: 4
      Item {
        width: parent.width
        height: clearButton.height
        Text {
          anchors.verticalCenter: parent.verticalCenter
          text: "Charge while asleep"
          color: Theme.subtext
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize - 1
          font.bold: true
        }
        Choice {
          id: clearButton
          objectName: "clearHistory"
          visible: panel.report !== null && panel.report.sleeps.length > 0
          anchors.right: parent.right
          checkable: false
          label: "Clear history"
          onPicked: clear.running = true
        }
      }
      // The last five; `subcult battery` lists all that are kept.
      Repeater {
        model: panel.report ? panel.report.sleeps.slice(0, 5) : []
        delegate: Item {
          id: row
          required property var modelData
          required property int index
          readonly property string length: Model.sleepLength(modelData)
          width: parent.width
          height: change.height
          Text {
            text: Qt.formatDateTime(new Date(row.modelData.before.time), "ddd d MMM HH:mm") + (row.length ? ", " + row.length : "")
            color: Theme.subtext
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize - 1
          }
          Text {
            id: change
            objectName: "sleep_" + row.index
            anchors.right: parent.right
            text: Model.sleepText(row.modelData)
            color: Theme.text
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize - 1
          }
        }
      }
      Text {
        objectName: "historyNote"
        visible: text !== ""
        width: parent.width
        text: panel.historyError !== "" ? panel.historyError
          : panel.report && panel.report.sleeps.length === 0 ? "No sleeps recorded yet." : ""
        wrapMode: Text.Wrap
        color: panel.historyError !== "" ? Theme.warning : Theme.subtext
        font.family: Style.uiFontFamily
        font.pixelSize: Style.fontSize - 1
      }
    }

    Rectangle {
      width: parent.width
      height: 1
      color: Theme.surface
    }

    DellControls {
      objectName: "dellControls"
      visible: panel.dell
      width: parent.width
    }

    Text {
      visible: !panel.dell
      text: "Power profile"
      color: Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
      font.bold: true
    }

    Flow {
      visible: !panel.dell
      width: parent.width
      spacing: 6
      Repeater {
        model: Model.profiles(PowerProfiles.hasPerformanceProfile)
        delegate: Choice {
          required property var modelData
          objectName: "powerProfile_" + modelData.id
          label: modelData.name
          active: modelData.id === panel.current
          onPicked: panel.select(modelData.id)
        }
      }
    }

    Text {
      visible: PowerProfiles.degradationReason !== PerformanceDegradationReason.None // qmllint disable missing-property
      width: parent.width
      text: "Performance is held back: " + PerformanceDegradationReason.toString(PowerProfiles.degradationReason) // qmllint disable missing-property
      wrapMode: Text.Wrap
      color: Theme.warning
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
    }

    Rectangle { width: parent.width; height: 1; color: Theme.surface }
    Text {
      text: "Bar display"
      color: Theme.subtext
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
      font.bold: true
    }
    Text { text: "Battery"; color: Theme.subtext; font.family: Style.uiFontFamily; font.pixelSize: Style.fontSize - 1 }
    Flow {
      width: parent.width
      spacing: 6
      Repeater {
        model: [{id: "icon", name: "Icon"}, {id: "icon-percentage", name: "Icon and percentage"}]
        delegate: Choice {
          required property var modelData
          objectName: "chargeDisplay_" + modelData.id
          label: modelData.name
          active: modelData.id === Model.chargeDisplay(panel.settings)
          onPicked: panel.setDisplay("chargeDisplay", modelData.id)
        }
      }
    }
    Text { text: "Power profile"; color: Theme.subtext; font.family: Style.uiFontFamily; font.pixelSize: Style.fontSize - 1 }
    Flow {
      width: parent.width
      spacing: 6
      Repeater {
        model: [{id: "off", name: "Off"}, {id: "icon", name: "Icon"}, {id: "icon-text", name: "Icon and text"}]
        delegate: Choice {
          required property var modelData
          objectName: "profileDisplay_" + modelData.id
          label: modelData.name
          active: modelData.id === Model.profileDisplay(panel.settings)
          onPicked: panel.setDisplay("profileDisplay", modelData.id)
        }
      }
    }
    Text {
      visible: panel.saveError !== ""
      width: parent.width
      text: panel.saveError
      wrapMode: Text.Wrap
      color: Theme.warning
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
    }
  }
}
