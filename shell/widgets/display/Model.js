.pragma library
// The display widget: the bar glyph's tooltip, and the geometry of the
// arrangement panel. Displays are rectangles in Hyprland's logical pixels,
// as `subcult display layout` reports them. Pure.

// How much edge two displays share at least, so the pointer gets across.
const CONTACT = 64

function tooltip(screen) {
  return screen && typeof screen.name === "string" ? screen.name : ""
}

function parse(text) {
  try {
    const p = JSON.parse(text)
    return p && Array.isArray(p.monitors) ? p : null
  } catch (e) {
    return null
  }
}

// The enabled displays of a profile. Quarter turns swap the mode's sides,
// and the scale divides them, rounded as Hyprland does.
function rects(profile) {
  const out = []
  for (const m of (profile && profile.monitors) || []) {
    const mode = /^(\d+)x(\d+)@/.exec(m.mode), at = /^(-?\d+)x(-?\d+)$/.exec(m.position)
    if (m.disabled || !mode || !at || !(m.scale > 0))
      continue
    const turned = m.transform % 2 === 1
    out.push({
      name: m.connector, description: m.description, scale: m.scale, turned: turned,
      mode: mode[1] + " × " + mode[2],
      x: Number(at[1]), y: Number(at[2]),
      w: Math.round(Number(mode[turned ? 2 : 1]) / m.scale),
      h: Math.round(Number(mode[turned ? 1 : 2]) / m.scale)
    })
  }
  return out
}

// The profile with the rectangles' positions.
function moved(profile, list) {
  return Object.assign({}, profile, {
    monitors: profile.monitors.map(m => {
      const r = list.find(r => r.name === m.connector)
      return r && !m.disabled ? Object.assign({}, m, { position: r.x + "x" + r.y }) : m
    })
  })
}

function same(a, b) {
  return a.length === b.length && a.every((r, i) => r.name === b[i].name && r.x === b[i].x && r.y === b[i].y)
}

function at(r, x, y) {
  return Object.assign({}, r, { x: Math.round(x), y: Math.round(y) })
}

function overlap(a, b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
}

function touch(a, b) {
  return (a.x + a.w === b.x || b.x + b.w === a.x) && a.y < b.y + b.h && b.y < a.y + a.h
    || (a.y + a.h === b.y || b.y + b.h === a.y) && a.x < b.x + b.w && b.x < a.x + a.w
}

function free(r, list) {
  return !list.some(o => overlap(r, o))
}

// Every display reachable from every other, and none on top of another.
function valid(list) {
  if (list.some((r, i) => !free(r, list.slice(i + 1))))
    return false
  const reached = list.slice(0, 1)
  for (let i = 0; i < reached.length; i++)
    for (const r of list)
      if (reached.indexOf(r) < 0 && touch(r, reached[i]))
        reached.push(r)
  return reached.length === list.length
}

// A start for a side of this length that shares enough of the other side.
function along(v, length, start, size) {
  const contact = Math.min(CONTACT, length, size)
  return Math.max(start - length + contact, Math.min(start + size - contact, v))
}

// The free place nearest to x, y against the edge of another display. Within
// `magnet` pixels the sides line up with, or meet, those of any other one.
function snap(r, others, x, y, magnet) {
  // The stops this display can reach, and the start asked for: at the
  // nearest of those stops when it is close.
  const starts = (v, length, start, size, stops) => {
    const reach = stops.filter(s => s === along(s, length, start, size))
    const near = reach.filter(s => Math.abs(v - s) <= magnet).sort((a, b) => Math.abs(v - a) - Math.abs(v - b))
    return [near.length > 0 ? near[0] : along(v, length, start, size)].concat(reach)
  }
  // Where a side can line up with or meet another display's.
  const left = [], top = []
  for (const q of others) {
    left.push(q.x, q.x + q.w - r.w, q.x - r.w, q.x + q.w)
    top.push(q.y, q.y + q.h - r.h, q.y - r.h, q.y + q.h)
  }
  let best = null, least = Infinity
  const offer = (px, py) => {
    const c = at(r, px, py), d = (c.x - x) * (c.x - x) + (c.y - y) * (c.y - y)
    if (d < least && free(c, others)) {
      best = c
      least = d
    }
  }
  for (const o of others) {
    // Where asked, or past a third display that is in the way.
    const xs = starts(x, r.w, o.x, o.w, left), ys = starts(y, r.h, o.y, o.h, top)
    for (const px of xs) {
      offer(px, o.y - r.h)
      offer(px, o.y + o.h)
    }
    for (const py of ys) {
      offer(o.x - r.w, py)
      offer(o.x + o.w, py)
    }
  }
  return best || r
}

// Closes gaps and parts overlaps, moving as little as it can.
function settle(list) {
  if (valid(list))
    return list
  const out = list.slice(), placed = [list[0]]
  let rest = list.slice(1)
  while (rest.length > 0) {
    let pick = null, to = null, least = Infinity
    for (const r of rest) {
      const c = placed.some(p => touch(r, p)) && free(r, placed) ? r : snap(r, placed, r.x, r.y, 0)
      const d = Math.abs(c.x - r.x) + Math.abs(c.y - r.y)
      if (d < least) {
        pick = r
        to = c
        least = d
      }
    }
    out[list.indexOf(pick)] = to
    placed.push(to)
    rest = rest.filter(r => r !== pick)
  }
  return out
}

function without(list, i) {
  return list.filter((r, n) => n !== i)
}

function put(others, i, r) {
  return others.slice(0, i).concat([r], others.slice(i))
}

// Display i dropped at x, y. The others move only when it leaves a gap
// between them.
function drop(list, i, x, y, magnet) {
  if (list.length < 2)
    return list
  const others = without(list, i)
  const next = put(others, i, snap(list[i], others, x, y, magnet))
  if (valid(next))
    return next
  const settled = settle(others)
  return put(settled, i, snap(list[i], settled, x, y, magnet))
}

// The keyboard's drag: display i to the nearest free side of another one in
// that direction (dx or dy is -1 or 1), or where it is when there is none.
function hop(list, i, dx, dy) {
  const r = list[i], others = settle(without(list, i))
  let best = null, least = Infinity
  for (const o of others) {
    const c = dx !== 0
      ? at(r, dx < 0 ? o.x - r.w : o.x + o.w, r.y < o.y + o.h && o.y < r.y + r.h ? along(r.y, r.h, o.y, o.h) : o.y)
      : at(r, r.x < o.x + o.w && o.x < r.x + r.w ? along(r.x, r.w, o.x, o.w) : o.x, dy < 0 ? o.y - r.h : o.y + o.h)
    const ahead = (c.x - r.x) * dx + (c.y - r.y) * dy
    const d = Math.abs(c.x - r.x) + Math.abs(c.y - r.y)
    if (ahead > 0 && d < least && free(c, others)) {
      best = c
      least = d
    }
  }
  return best ? put(others, i, best) : list
}

// The scale and offset that centre the displays in an area, with room to
// drag one past the others.
function view(list, width, height) {
  if (list.length === 0)
    return { zoom: 1, x: 0, y: 0 }
  const left = Math.min(...list.map(r => r.x)), right = Math.max(...list.map(r => r.x + r.w))
  const top = Math.min(...list.map(r => r.y)), bottom = Math.max(...list.map(r => r.y + r.h))
  const zoom = 0.75 * Math.min(width / (right - left), height / (bottom - top))
  return { zoom: zoom, x: width / 2 - zoom * (left + right) / 2, y: height / 2 - zoom * (top + bottom) / 2 }
}

function describe(r) {
  return r.name + ": " + r.mode + (r.turned ? ", rotated" : "") + ", scale " + Number(r.scale.toFixed(2)) + ", at " + r.x + ", " + r.y
}

// What a line from `subcult display preview` means for the panel.
function reply(line) {
  const word = line.split(" ", 1)[0], rest = line.slice(word.length + 1)
  switch (word) {
  case "previewing": return { seconds: Number(rest), message: "" }
  case "kept": return { seconds: 0, message: "Saved as " + rest + "." }
  case "reverted": return { seconds: 0, message: rest === "timeout" ? "Not confirmed in time. The old arrangement is back."
    : rest === "displays changed" ? "A display was connected or disconnected. The old arrangement is back."
    : "The old arrangement is back." }
  }
  return null
}
