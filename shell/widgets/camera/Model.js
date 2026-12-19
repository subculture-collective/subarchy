.pragma library
// The lines of the camera panel's helper, `subcult camera watch` (one JSON
// object each), and the arithmetic of its sliders.

const none = { id: 0, name: "", type: "integer", min: 0, max: 0, step: 1, default: 0, value: 0, inactive: true }

function initial() {
  return { listed: false, cameras: [], path: "", controls: [], message: "" }
}

// The panel's state after one line from the helper.
function step(state, line) {
  let e = null
  try {
    e = JSON.parse(line)
  } catch (err) {
    // handled as an unknown event below
  }
  const s = Object.assign({}, state)
  switch (e ? e.event : "") {
  case "cameras":
    s.listed = true
    s.cameras = e.cameras || []
    return s
  case "controls":
    s.path = e.path
    s.controls = e.controls || []
    s.message = ""
    return s
  case "error":
    s.message = e.message
    // New objects, so a slider goes back to the value the camera kept.
    s.controls = s.controls.map(c => Object.assign({}, c))
    return s
  case "closed":
    s.path = ""
    s.controls = []
    s.message = e.message
    return s
  }
  s.message = "The camera helper sent something unexpected. Reopen the panel to retry."
  return s
}

// Cameras of one model share a name; those get their device as well.
function label(camera, cameras) {
  const name = camera.name || camera.path
  return cameras.filter(c => c.name === camera.name).length > 1 ? name + " (" + camera.path.replace("/dev/", "") + ")" : name
}

function changed(controls) {
  return controls.some(c => !c.inactive && c.value !== c.default)
}

function clamp(control, value) {
  const steps = Math.round((value - control.min) / control.step)
  const last = Math.floor((control.max - control.min) / control.step)
  return control.min + Math.max(0, Math.min(last, steps)) * control.step
}

// The value at a point of the slider, from 0 to 1, on the control's steps.
function valueAt(control, fraction) {
  return clamp(control, control.min + fraction * (control.max - control.min))
}

function fraction(control, value) {
  return control.max > control.min ? Math.max(0, Math.min(1, (value - control.min) / (control.max - control.min))) : 0
}
