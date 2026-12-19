import QtQuick
import QtTest

import "../services/AlertsModel.js" as Model

TestCase {
  name: "Alerts"

  // A present battery; discharging follows the power source unless given.
  function at(percent, onBattery, discharging) {
    return { present: true, percent: percent, onBattery: onBattery, discharging: discharging === undefined ? onBattery : discharging }
  }

  function run(readings) {
    let s = Model.initial()
    const fired = []
    for (const r of readings) {
      const out = Model.step(s, r)
      s = out.state
      fired.push(out.alerts.join("+"))
    }
    return fired
  }

  function test_lowOncePerCrossing() {
    compare(run([at(25, true), at(20, true), at(19, true), at(21, true), at(19, true)]),
      ["", "low", "", "", ""], "a wobble around 20 % does not fire again")
  }

  function test_rearmsAboveHysteresis() {
    compare(run([at(20, true), at(26, true), at(20, true)]), ["low", "", "low"])
  }

  function test_criticalThenNotLowAgain() {
    compare(run([at(15, true), at(10, true), at(9, true), at(12, true), at(9, true), at(16, true), at(10, true)]),
      ["low", "critical", "", "", "", "", "critical"])
  }

  function test_nothingWhileCharging() {
    compare(run([at(5, false), at(5, true)]), ["", "critical"], "plugging in re-arms; unplugging at 5 % fires")
    compare(run([at(19, false)]), [""])
  }

  function test_chargeRearms() {
    compare(run([at(19, true), at(19, false), at(19, true)]), ["low", "", "low"])
    compare(run([at(19, true), at(19, true, false), at(19, false), at(19, true)]), ["low", "", "", "low"],
      "the power source and the battery state change one at a time")
  }

  function test_drainOnAc() {
    compare(run([at(21, false, true), at(20, false, true), at(19, false, true), at(10, false, true), at(9, false, true)]),
      ["", "low", "", "critical", ""])
  }

  function test_weakDockDoesNotRepeat() {
    compare(run([at(20, false, true), at(20, false, false), at(20, false, true), at(21, false, false), at(20, false, true),
      at(10, false, true), at(10, false, false), at(10, false, true)]),
      ["low", "", "", "", "", "critical", "", ""], "on AC the state flaps between charging and draining")
  }

  function test_weakDockAfterUnplugged() {
    compare(run([at(19, true), at(19, false, true), at(19, false, true)]), ["low", "", ""],
      "plugging into a charger that cannot keep up is not a charge")
  }

  function test_recoveryOnAcRearms() {
    compare(run([at(20, false, true), at(26, false, false), at(20, false, true)]), ["low", "", "low"])
  }

  function test_fullOnAcNeverFires() {
    compare(run([at(5, false, false), at(100, false, false)]), ["", ""])
  }

  function test_absentBattery() {
    const gone = { present: false, percent: 0, onBattery: false, discharging: false }
    compare(run([gone, gone]), ["", ""])
    compare(run([at(19, true), gone, at(19, true)]), ["low", "", ""], "an absent reading changes nothing")
  }

  function test_badReading() {
    compare(run([at(NaN, true), at("x", true)]), ["", ""])
  }

  function test_message() {
    compare(Model.message("critical", 9)[0], "critical")
    verify(Model.message("low", 19)[2].indexOf("19%") >= 0)
  }

  // Thermal: one event per step, at a time in minutes.
  function thermalRun(steps) {
    let s = Model.thermalInitial()
    const fired = []
    for (const st of steps) {
      const out = Model.thermalStep(s, st.e, st.min * 60000)
      s = out.state
      fired.push(out.alert || "")
    }
    return fired
  }

  readonly property var hotUp: ({ zone: 0, type: "SKIN", kind: "hot", temp: 83000, tripTemp: 82050, direction: "up" })
  readonly property var hotDown: ({ zone: 0, type: "SKIN", kind: "hot", temp: 79000, tripTemp: 82050, direction: "down" })
  readonly property var critUp: ({ zone: 0, type: "SKIN", kind: "critical", temp: 88000, tripTemp: 87050, direction: "up" })
  readonly property var passiveUp: ({ zone: 2, type: "TCPU", kind: "passive", temp: 95000, tripTemp: 95000, direction: "up" })

  function test_thermalOncePerExcursion() {
    compare(thermalRun([{ e: hotUp, min: 0 }, { e: hotUp, min: 1 }, { e: hotDown, min: 2 }]), ["hot", "", ""],
      "a second up without a down does not fire")
  }

  function test_thermalCooldown() {
    compare(thermalRun([
      { e: hotUp, min: 0 }, { e: hotDown, min: 1 }, { e: hotUp, min: 2 }, { e: hotDown, min: 3 }, { e: hotUp, min: 25 }
    ]), ["hot", "", "", "", "hot"], "an up within 20 minutes of the last alert waits; after it fires")
    compare(thermalRun([{ e: critUp, min: 0 }, { e: critUp, min: 1 }, { e: hotUp, min: 1 }]), ["critical", "", "hot"],
      "hot and critical are armed apart")
  }

  function test_thermalIgnoresGovernorTrips() {
    compare(thermalRun([{ e: passiveUp, min: 0 }, { e: null, min: 0 }]), ["", ""])
  }

  function test_thermalZonesApart() {
    const other = Object.assign({}, hotUp, { zone: 5, type: "SEN4" })
    compare(thermalRun([{ e: hotUp, min: 0 }, { e: other, min: 0 }]), ["hot", "hot"])
  }

  function test_parseThermal() {
    const e = Model.parseThermal('{"zone":0,"type":"SKIN","trip":3,"kind":"hot","tripTemp":82050,"temp":83000,"direction":"up"}')
    compare(e.zone, 0)
    compare(e.kind, "hot")
    compare(e.direction, "up")
    compare(Model.parseThermal("not json"), null)
    compare(Model.parseThermal('{"direction": "up"}'), null, "no zone")
    compare(Model.parseThermal('[1]'), null)
  }

  function test_thermalMessage() {
    const m = Model.thermalMessage(hotUp)
    compare(m[0], "normal")
    compare(m[1], "Running hot")
    verify(m[2].indexOf("SKIN at 83 °C, past its hot trip at 82 °C") === 0, m[2])
    compare(Model.thermalMessage(critUp)[0], "critical")
    verify(Model.thermalMessage({ zone: 4, type: "", kind: "hot", temp: 70000, tripTemp: 0, direction: "up" })[2].indexOf("zone 4 at 70 °C.") === 0)
  }
}
