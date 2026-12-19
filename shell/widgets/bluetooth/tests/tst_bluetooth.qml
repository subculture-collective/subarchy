import QtQuick
import QtTest
import "../Model.js" as Model

TestCase {
  name: "Bluetooth"

  readonly property var buds: ({ name: "Buds", address: "AA", paired: true, connected: true, state: 1, batteryAvailable: true, battery: 0.72 })
  readonly property var mouse: ({ name: "", deviceName: "MX Master", address: "BB", paired: true, connected: false, state: 0, batteryAvailable: false })
  readonly property var stranger: ({ name: "Phone", address: "CC", paired: false, bonded: false, connected: false, state: 0 })
  readonly property var bonded: ({ name: "Keys", address: "DD", paired: false, bonded: true, connected: false, state: 3 })

  function test_paired() {
    compare(Model.paired([stranger, mouse, buds, bonded, null]).map(Model.label), ["Buds", "Keys", "MX Master"], "connected first, then by name; unpaired dropped")
    compare(Model.paired([]), [])
  }

  function test_texts() {
    compare(Model.label(mouse), "MX Master", "the device name when the alias is empty")
    compare(Model.label({ address: "EE" }), "EE")
    compare(Model.stateText(buds), "Connected")
    compare(Model.stateText(mouse), "Not connected")
    compare(Model.stateText(bonded), "Connecting…")
    compare(Model.batteryText(buds), "72 %")
    compare(Model.batteryText(mouse), "")
    compare(Model.action(buds), "disconnect")
    compare(Model.action(mouse), "connect")
    compare(Model.action(bonded), "", "nothing while connecting")
    compare(Model.action({ pairing: true }), "")
    compare(Model.stateText({ pairing: true }), "Pairing…")
  }

  function test_nearby() {
    compare(Model.nearby([buds, mouse, stranger, bonded, null, "invalid"]).map(Model.label), ["Phone"])
  }

  function test_nearbyOrderAndIdentity() {
    const zed = { name: "Zed", address: "11" }, amp = { name: "Amp", address: "22" }
    compare(Model.nearby([zed, amp]).map(d => d.address), ["11", "22"], "discovery order: a new device never moves a row")
    compare(Model.nearby([zed, amp, { name: "Zed again", address: "11" }]).map(d => d.address), ["11", "22"], "one row per address")
    compare(Model.nearby([{ name: "Buds", address: "33" }, { name: "Buds", address: "44" }]).length, 2)
  }

  function test_title() {
    const a = { name: "Buds", address: "AA" }, b = { name: "Buds", address: "BB" }, other = { name: "Keys", address: "CC" }
    compare(Model.title(a, [a, b, other]), "Buds (AA)")
    compare(Model.title(other, [a, b, other]), "Keys")
    compare(Model.title(a, [a, a, null]), "Buds", "a repeated event is not a second device")
    verify(Model.shared(a, [a, b]) && !Model.shared(a, [a]))
  }

  function test_pairing_messages() {
    compare(Model.pairingEvent('{"event":"ready"}').event, "ready")
    compare(Model.pairingEvent('{"event":"prompt","id":1,"kind":"confirmation","code":"000123"}').code, "000123")
    for (const line of ['null', '[]', '{}', 'bad', '{"event":"prompt","id":true,"kind":"pin"}', '{"event":"prompt","id":1,"kind":"confirmation","code":"<b>"}', '{"event":"result","ok":"true","message":"wrong type"}'])
      compare(Model.pairingEvent(line), null)
    verify(Model.promptText({ kind: "pin" }, "Keys").indexOf("Keys") >= 0)
    verify(Model.promptText({ kind: "confirmation" }, "Keys").indexOf("match") >= 0)
  }
}
