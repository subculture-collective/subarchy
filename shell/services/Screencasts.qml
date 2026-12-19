pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Services.Pipewire
import "../widgets/indicators/Model.js" as Model

// Open capture sessions of the compositor's own protocols (wf-recorder over
// wlr-screencopy, toplevel export), which make no PipeWire node. One count
// for the whole shell, kept from Hyprland's `screencast` events, so a bar
// created later (a monitor plugged in, a reloaded widget) still shows a
// recording that started before it. shell.qml references it so it counts
// from shell start.
//
// gpu-screen-recorder reads the screen through KMS, which neither Hyprland
// nor PipeWire sees; `subcult capture recording` sets `recording` over IPC
// while it runs.
//
// With `--audio` it also sets `microphone`, and the one peak monitor here
// reads the level of the default source, which is what the recorder records
// and follows. It keeps the latest peak only, no audio, and has a stream
// only while there is such a recording and a source.
Singleton {
  id: root

  property int count: 0
  property bool recording: false
  property bool microphone: false

  // The source being metered, or null.
  readonly property var metered: recording && microphone ? Pipewire.defaultAudioSource : null
  readonly property real level: monitor.peak

  PwNodePeakMonitor {
    id: monitor
    node: root.metered
    // Off without a node, so a source that goes leaves no stream behind.
    enabled: root.metered !== null
  }

  PwObjectTracker {
    objects: root.metered ? [root.metered] : []
  }

  IpcHandler {
    target: "subcult.screencasts"
    function setRecording(on: bool): void {
      root.recording = on
      if (!on)
        root.microphone = false
    }
    function setMicrophone(on: bool): void {
      root.microphone = on
    }
    // For tests.
    function state(): string {
      return JSON.stringify({ recording: root.recording, microphone: root.microphone,
        source: root.metered ? root.metered.name : "", level: root.level })
    }
  }

  Connections {
    target: Hyprland
    function onRawEvent(event) {
      if (event.name === "screencast")
        root.count = Model.screencasts(root.count, event.data)
    }
  }
}
