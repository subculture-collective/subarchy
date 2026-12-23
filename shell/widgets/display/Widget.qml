import QtQuick
import qs.Commons
import qs.Ui
import "Model.js" as Model
import "../../Commons/Glyphs.js" as Glyphs

// A monitor glyph naming this output; shown on Minimal bars too, as on
// the Linux workstation. A click opens the arrangement panel.
BarWidget {
  id: root

  implicitWidth: button.implicitWidth

  IconButton {
    id: button
    anchors.verticalCenter: parent.verticalCenter
    glyph: Glyphs.display
    color: Theme.subtext
    tooltip: Model.tooltip(root.screen)
    onClicked: root.openPanel()
  }
}
