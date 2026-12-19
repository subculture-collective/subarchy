import QtQuick
import qs.Commons
import qs.Ui
import "../../Commons/Glyphs.js" as Glyphs

// Camera controls (off by default: add "subcult.camera" to the bar layout).
// Only a button: no camera is looked for until a click opens the panel.
BarWidget {
  id: root

  implicitWidth: button.implicitWidth

  IconButton {
    id: button
    anchors.verticalCenter: parent.verticalCenter
    glyph: Glyphs.camera
    color: Theme.subtext
    tooltip: "Camera controls"
    onClicked: root.openPanel()
  }
}
