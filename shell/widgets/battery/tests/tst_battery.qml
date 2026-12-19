import QtQuick
import QtTest
import "../Model.js" as Model

TestCase {
  name: "Battery"

  function test_displayChoices() {
    compare(Model.chargeDisplay({}), "icon-percentage")
    compare(Model.profileDisplay({}), "icon-text")
    for (const charge of ["icon", "icon-percentage"])
      for (const profile of ["off", "icon", "icon-text"]) {
        compare(Model.chargeDisplay({chargeDisplay: charge}), charge)
        compare(Model.profileDisplay({profileDisplay: profile}), profile)
      }
    compare(Model.chargeDisplay({chargeDisplay: "broken"}), "icon-percentage")
    compare(Model.profileDisplay({profileDisplay: "broken"}), "icon-text")
  }

  function test_visible() {
    verify(Model.visible({ isPresent: true, isLaptopBattery: true }))
    verify(!Model.visible({ isPresent: true, isLaptopBattery: false }), "a mouse battery")
    verify(!Model.visible(null))
    verify(!Model.visible({ isPresent: false, isLaptopBattery: true }), "no battery present")
  }

  function test_percent() {
    compare(Model.percent(0.734), 73)
    compare(Model.percent(42), 42)
    compare(Model.percent(1), 100)
    compare(Model.percent(undefined), 0)
  }

  function test_texts() {
    compare(Model.stateText(1), "Charging")
    compare(Model.stateText(2), "Discharging")
    compare(Model.stateText(4), "Fully charged")
    compare(Model.stateText(5), "Not charging (charge limit)")
    compare(Model.stateText(0), "Unknown")
    compare(Model.duration(0), "")
    compare(Model.duration(1500), "25 min")
    compare(Model.duration(7500), "2 h 05 min")
    compare(Model.remainingText(2, 7500, 0), "2 h 05 min left")
    compare(Model.remainingText(2, 0, 0), "Estimating time left")
    compare(Model.remainingText(1, 0, 1800), "30 min to full")
    compare(Model.remainingText(4, 0, 0), "")
    compare(Model.rateText(12.34, 2), "−12.3 W")
    compare(Model.rateText(-8.1, 1), "+8.1 W")
    compare(Model.rateText(0.01, 2), "")
    compare(Model.healthText({health: 87.6}), "Health 88 %")
    compare(Model.healthText({health: null}), "Health unknown")
    compare(Model.healthText(null), "", "not read yet")
    compare(Model.profiles(false).map(p => p.id), ["power-saver", "balanced"])
    compare(Model.profiles(true).map(p => p.id), ["power-saver", "balanced", "performance"])
  }

  function sleep(before, after, hours, external) {
    const at = Date.UTC(2026, 11, 18, 22, 10)
    return {
      before: {time: new Date(at).toISOString(), percent: before, external: false},
      after: {time: new Date(at + hours * 3600000).toISOString(), percent: after, external: external === true}
    }
  }

  function test_report() {
    compare(Model.report(""), null)
    compare(Model.report("{half"), null)
    compare(Model.report("[]"), null)
    const r = Model.report(JSON.stringify({present: true, health: null, sleeps: [sleep(80, 76, 8)]}))
    compare(r.health, null)
    compare(r.sleeps.length, 1)
    compare(Model.report('{"present":true,"health":91}').sleeps, [])
  }

  function test_sleepTexts() {
    compare(Model.sleepText(sleep(80, 76, 8)), "−4 %, 0.5 %/h")
    compare(Model.sleepText(sleep(80, 79.5, 0.5)), "−0.5 %", "too short for a rate")
    compare(Model.sleepText(sleep(80, 80, 8)), "No change")
    compare(Model.sleepText(sleep(40, 90.2, 2, true)), "+50.2 %, charger")
    compare(Model.sleepText(sleep(80, 78, 8, true)), "−2 %, charger", "no rate when a charger was in")
    compare(Model.sleepText(sleep(null, 76, 8)), "Unknown")
    compare(Model.sleepText(sleep(80, null, 8)), "Unknown")
    compare(Model.sleepText({before: {time: "2026-12-18T22:10:00Z", percent: 80}, after: null}), "No wake recorded")
    compare(Model.sleepLength(sleep(80, 76, 7.5)), "7 h 30 min")
    compare(Model.sleepLength(sleep(80, 76, -1)), "", "the clock was set back")
    compare(Model.sleepLength({before: {}, after: null}), "")
    compare(Model.sleepText(sleep(80, 76, -1)), "−4 %")
  }
}
