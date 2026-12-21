import QtQuick
import Quickshell.Hyprland
import Quickshell.Services.Mpris
import qs.services
import "widgets/media/Model.js" as MediaModel

// Global shortcuts that belong to no overlay of their own: the bar's
// panels, the media player and the notifications. The keys are in
// default/hypr/bindings.lua.
QtObject {
  id: root

  // Opens a widget's panel, or closes it when it is open: function(id).
  required property var togglePanel

  // The player the media widget shows.
  function player() {
    const players = Mpris.players ? Mpris.players.values : [] // qmllint disable missing-property
    const picked = MediaModel.pick(players.map(p => ({ id: p.dbusName, playing: p.isPlaying, p: p })), MediaChoice.chosenId)
    return picked ? picked.p : null
  }

  function media(what) {
    const p = root.player()
    if (!p)
      return
    if (what === "play" && p.canTogglePlaying)
      p.togglePlaying()
    else if (what === "next" && p.canGoNext)
      p.next()
    else if (what === "previous" && p.canGoPrevious)
      p.previous()
  }

  readonly property list<QtObject> shortcuts: [
    Key { name: "panel-audio"; onPressed: root.togglePanel("subcult.audio") },
    Key { name: "panel-bluetooth"; onPressed: root.togglePanel("subcult.bluetooth") },
    Key { name: "panel-display"; onPressed: root.togglePanel("subcult.display") },
    Key { name: "panel-network"; onPressed: root.togglePanel("subcult.network") },
    Key { name: "panel-battery"; onPressed: root.togglePanel("subcult.battery") },
    Key { name: "panel-notifications"; onPressed: root.togglePanel("subcult.notifications") },
    Key { name: "media-play"; onPressed: root.media("play") },
    Key { name: "media-next"; onPressed: root.media("next") },
    Key { name: "media-previous"; onPressed: root.media("previous") },
    Key { name: "notification-dismiss"; onPressed: Notifications.dismissNewest() },
    Key { name: "notification-dismiss-all"; onPressed: Notifications.dismissAll() },
    Key { name: "notification-dnd"; onPressed: Notifications.dnd = !Notifications.dnd }
  ]

  component Key: GlobalShortcut {
    appid: "subcult"
    description: name
  }
}
