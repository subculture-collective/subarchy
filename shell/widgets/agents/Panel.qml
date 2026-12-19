pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui
import "Model.js" as Model

// Per agent: tokens today and this week, the pace over the last hour, the
// sessions active today, each rate limit with its reset, and buttons that
// start the agent, open its own session picker or start it against one of the
// user's local models, in a terminal. Runs the usage
// command once when it opens (the command's cache makes that cheap); exists
// only while open.
PanelBase {
  id: panel

  property var report: null
  readonly property var all: report ? report.agents : []

  implicitWidth: 320
  implicitHeight: column.implicitHeight

  Component.onCompleted: query.running = true

  function launch(args) {
    Quickshell.execDetached(Model.launchArgv(args))
    panel.closePanel()
  }

  component ActionButton: Button {
    id: control
    height: 28
    font.family: Style.uiFontFamily
    font.pixelSize: Style.fontSize - 1
    contentItem: Text {
      text: control.text
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
      color: Theme.text
      font: control.font
    }
    background: Rectangle {
      radius: 3
      color: control.down ? Theme.selection : Theme.surface
      border.width: 1
      border.color: control.activeFocus ? Theme.accent : Theme.surface
    }
  }

  Process {
    id: query
    command: ["subcult", "agent", "usage", "--json"]
    stdout: StdioCollector {
      onStreamFinished: panel.report = Model.parse(text)
    }
  }

  Column {
    id: column
    width: panel.implicitWidth
    spacing: 8

    Text {
      visible: panel.report === null
      text: query.running ? "Reading the agents' files…" : "subcult agent usage gave no answer"
      color: Theme.muted
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize
    }

    Repeater {
      model: panel.all
      delegate: Column {
        id: agent
        required property var modelData
        readonly property var today: modelData.today || ({})
        readonly property var week: modelData.week || ({})
        width: column.width
        spacing: 3

        Row {
          width: parent.width
          Text {
            text: agent.modelData.name + (agent.modelData.plan ? " · " + agent.modelData.plan : "")
            color: Theme.text
            font.family: Style.uiFontFamily
            font.pixelSize: Style.fontSize
            font.bold: true
          }
        }
        Text {
          visible: text !== ""
          width: parent.width
          text: Model.note(agent.modelData)
          wrapMode: Text.Wrap
          color: Theme.muted
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize - 1
        }
        Text {
          visible: agent.modelData.found
          width: parent.width
          text: "Today " + Model.tokens(agent.today.total) + " (" + Model.tokens(agent.today.output) + " out) · week "
            + Model.tokens(agent.week.total) + " · " + Model.tokens(agent.modelData.paceHour) + "/h · "
            + agent.modelData.sessions + (agent.modelData.sessions === 1 ? " session" : " sessions")
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
          color: Theme.subtext
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize - 1
        }
        Repeater {
          model: agent.modelData.found && Array.isArray(agent.modelData.limits) ? agent.modelData.limits : []
          delegate: Column {
            id: lim
            required property var modelData
            readonly property real used: Math.max(0, Math.min(100, Number(modelData.usedPercent) || 0))
            width: agent.width
            spacing: 2
            Text {
              width: parent.width
              text: Model.limitText(lim.modelData, Clock.now)
              textFormat: Text.PlainText
              color: Theme.subtext
              font.family: Style.uiFontFamily
              font.pixelSize: Style.fontSize - 1
            }
            Rectangle {
              visible: !lim.modelData.expired
              width: parent.width
              height: 4
              radius: 2
              color: Theme.surface
              Rectangle {
                width: parent.width * lim.used / 100
                height: parent.height
                radius: 2
                color: lim.used >= 90 ? Theme.error : Theme.accent
              }
            }
          }
        }
        Text {
          visible: agent.modelData.found
          text: Array.isArray(agent.modelData.limits) && agent.modelData.limits.length > 0
            ? Model.limitsAt(agent.modelData) : "No limits on disk; the tool shows them itself"
          color: Theme.muted
          font.family: Style.uiFontFamily
          font.pixelSize: Style.fontSize - 2
        }
        Row {
          visible: agent.modelData.installed === true
          spacing: 6
          ActionButton {
            text: "New session"
            onClicked: panel.launch([agent.modelData.id])
          }
          ActionButton {
            visible: agent.modelData.resume === true
            text: "Resume…"
            onClicked: panel.launch([agent.modelData.id, "--resume"])
          }
        }
        // The user's local models: where prompts go and to which model, shown
        // beside the button and again in the terminal before it starts.
        Repeater {
          model: Model.models(panel.report, agent.modelData)
          delegate: Column {
            id: local
            required property var modelData
            width: agent.width
            spacing: 2
            Text {
              width: parent.width
              text: local.modelData.model + " at " + local.modelData.url
              textFormat: Text.PlainText
              wrapMode: Text.WrapAnywhere
              color: Theme.subtext
              font.family: Style.uiFontFamily
              font.pixelSize: Style.fontSize - 1
            }
            ActionButton {
              text: "New session on " + local.modelData.name
              onClicked: panel.launch([agent.modelData.id, "--model", local.modelData.name])
            }
          }
        }
      }
    }

    Text {
      visible: text !== ""
      width: parent.width
      text: panel.report && panel.report.modelsError ? "Local models: " + panel.report.modelsError : ""
      textFormat: Text.PlainText
      wrapMode: Text.Wrap
      color: Theme.error
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 1
    }

    Text {
      visible: panel.report !== null
      width: parent.width
      text: "Local files only · read " + (panel.report ? Qt.formatDateTime(new Date(panel.report.scannedAt), "hh:mm") : "")
      color: Theme.muted
      font.family: Style.uiFontFamily
      font.pixelSize: Style.fontSize - 2
    }
  }
}
