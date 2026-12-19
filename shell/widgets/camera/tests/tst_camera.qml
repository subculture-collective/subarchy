import QtQuick
import QtTest
import "../Model.js" as Model

TestCase {
  name: "Camera"

  readonly property var brightness: ({id: 1, name: "Brightness", type: "integer", min: -64, max: 64, step: 1, default: 0, value: 12, inactive: false})
  readonly property var temperature: ({id: 2, name: "White Balance Temperature", type: "integer", min: 2800, max: 6505, step: 10, default: 4600, value: 4600, inactive: true})

  function test_events() {
    let s = Model.initial()
    verify(!s.listed)
    s = Model.step(s, '{"event":"cameras"}')
    verify(s.listed)
    compare(s.cameras, [])
    s = Model.step(s, '{"event":"cameras","cameras":[{"path":"/dev/video0","name":"A"}]}')
    compare(s.cameras.length, 1)
    s = Model.step(s, JSON.stringify({event: "controls", path: "/dev/video0", controls: [brightness]}))
    compare(s.path, "/dev/video0")
    compare(s.controls.length, 1)
    s = Model.step(s, '{"event":"error","path":"/dev/video0","message":"The camera refused the change."}')
    compare(s.message, "The camera refused the change.")
    compare(s.controls.length, 1, "a refused change keeps the camera")
    s = Model.step(s, '{"event":"controls","path":"/dev/video0"}')
    compare(s.message, "")
    compare(s.controls, [], "a camera without controls")
    s = Model.step(s, '{"event":"closed","path":"/dev/video0","message":"The camera was disconnected."}')
    compare(s.path, "")
    compare(s.message, "The camera was disconnected.")
    for (const line of ["", "{half", "null", '{"event":"new"}'])
      verify(Model.step(s, line).message.startsWith("The camera helper"), line)
  }

  function test_labels() {
    const a = {path: "/dev/video0", name: "Webcam"}
    const b = {path: "/dev/video2", name: "Webcam"}
    const c = {path: "/dev/video4", name: "Other"}
    compare(Model.label(a, [a, c]), "Webcam")
    compare(Model.label(a, [a, b, c]), "Webcam (video0)")
    compare(Model.label(c, [a, b, c]), "Other")
    compare(Model.label({path: "/dev/video6", name: ""}, []), "/dev/video6")
  }

  function test_slider() {
    compare(Model.fraction(brightness, 0), 0.5)
    compare(Model.valueAt(brightness, 0), -64)
    compare(Model.valueAt(brightness, 1.4), 64)
    compare(Model.valueAt(temperature, 0.5), 4650)
    compare(Model.valueAt(temperature, 1), 6500, "stays on a step inside the range")
    compare(Model.clamp(brightness, 65), 64)
    compare(Model.fraction({min: 3, max: 3}, 3), 0)
  }

  function test_changed() {
    verify(Model.changed([brightness]))
    verify(!Model.changed([Object.assign({}, brightness, {value: 0})]))
    verify(!Model.changed([Object.assign({}, temperature, {value: 3000})]), "the camera decides an inactive one")
  }
}
