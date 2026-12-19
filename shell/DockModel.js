.pragma library
// The dock's apps: the pinned ones in their own order, then every other app
// with an open window. Pins come from the bar config ("dock": {"pins":
// [...]}), never from what runs or from the launcher's favorites. A window
// is a Wayland toplevel; lookup turns its app id, or a pin, into a desktop
// entry { id, name, icon } or null.

// The pins as desktop entry ids, each once.
function pins(list) {
  const ids = (Array.isArray(list) ? list : [])
    .filter(id => typeof id === "string" && id !== "")
    .map(id => id.replace(/\.desktop$/, ""))
  return ids.filter((id, i) => ids.indexOf(id) === i)
}

// One item per app, { id, name, icon, pinned, launchable, windows }, however
// many windows it has. A pin whose app is not installed is left out (and
// stays in the config); an app without a desktop entry shows under its app
// id and can be neither pinned nor launched.
function items(pinList, windows, byId, lookup) {
  const out = []
  const index = {}
  const add = (id, entry, pinned) => {
    index[id] = { id: id, name: entry && entry.name ? entry.name : id, icon: entry && entry.icon ? entry.icon : id,
      pinned: pinned, launchable: !!entry, windows: [] }
    out.push(index[id])
  }
  for (const id of pins(pinList)) {
    const entry = byId(id)
    if (entry)
      add(id, entry, true)
  }
  for (const w of windows || []) {
    if (!w || !w.appId)
      continue
    const entry = lookup(w.appId)
    const id = entry ? entry.id : w.appId
    if (!index[id])
      add(id, entry, false)
    index[id].windows.push(w)
  }
  return out
}

// The window a click on an app goes to: the one used last, or the app's
// next window when one of them has the focus already. Null: nothing is
// open, so launch it.
function target(windows, recent, active) {
  if (windows.length === 0)
    return null
  const at = windows.indexOf(active)
  if (at >= 0)
    return windows[(at + 1) % windows.length]
  return (recent || []).find(w => windows.indexOf(w) >= 0) || windows[0]
}

// The windows by last use after one gets the focus; closed ones drop out.
function remember(recent, window, open) {
  return [window].concat((recent || []).filter(w => w !== window && open.indexOf(w) >= 0))
}

function togglePin(pinList, id) {
  const ids = pins(pinList)
  return ids.indexOf(id) >= 0 ? ids.filter(p => p !== id) : ids.concat([id])
}
