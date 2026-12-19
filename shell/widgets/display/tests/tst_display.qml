import QtQuick
import QtTest
import "../Model.js" as Model
import "../../../Commons/Glyphs.js" as Glyphs

TestCase {
  name: "Display"

  function rect(name, x, y, w, h) {
    return { name: name, x: x, y: y, w: w, h: h }
  }

  function places(list) {
    return list.map(r => r.name + " " + r.x + "," + r.y).join(" ")
  }

  function test_tooltipNamesTheOutput() {
    compare(Model.tooltip({ name: "eDP-1" }), "eDP-1")
  }

  function test_noScreenNoTooltip() {
    compare(Model.tooltip(null), "")
    compare(Model.tooltip({}), "")
  }

  function test_hasAGlyph() {
    verify(Glyphs.display.length > 0)
  }

  // Two identical panels, one of them rotated and at negative coordinates,
  // a fractional scale and a panel that is off.
  readonly property var profile: ({ name: "", monitors: [
    { description: "Samsung", connector: "eDP-1", mode: "3456x2160@60.001", position: "0x0", scale: 1.6, transform: 0, disabled: false },
    { description: "ONN", connector: "DP-3", mode: "1920x1080@60", position: "2160x0", scale: 1, transform: 0, disabled: false },
    { description: "ONN", connector: "DP-4", mode: "1920x1080@60", position: "-1080x-200", scale: 1, transform: 3, disabled: false },
    { description: "Off", connector: "DP-5", mode: "0x0@0", position: "0x0", scale: 0, transform: 0, disabled: true }] })

  function test_rectsFollowRotationAndScale() {
    const r = Model.rects(profile)
    compare(places(r), "eDP-1 0,0 DP-3 2160,0 DP-4 -1080,-200")
    compare([r[0].w, r[0].h, r[2].w, r[2].h].join(), "2160,1350,1080,1920")
    compare(Model.rects({ monitors: [{ connector: "A", mode: "2560x1440@60", position: "0x0", scale: 1.6666666, transform: 0 }] })[0].w, 1536)
    verify(Model.valid(r))
    compare(Model.describe(r[2]), "DP-4: 1920 × 1080, rotated, scale 1, at -1080, -200")
  }

  function test_movedChangesOnlyThatTwin() {
    const r = Model.rects(profile)
    r[1] = Model.at(r[1], 2160, -300)
    const p = Model.moved(profile, r)
    compare(p.monitors.map(m => m.position).join(), "0x0,2160x-300,-1080x-200,0x0")
    compare(p.monitors[0].mode, profile.monitors[0].mode)
    compare(profile.monitors[1].position, "2160x0", "the original is kept for Reset")
    verify(!Model.same(Model.rects(profile), r))
    verify(Model.same(Model.rects(profile), Model.rects(profile)))
  }

  function test_badLayoutIsNull() {
    compare(Model.parse("nope"), null)
    compare(Model.parse("{}"), null)
    compare(Model.parse('{"monitors":[]}').monitors.length, 0)
  }

  readonly property var pair: [rect("A", 0, 0, 2560, 1440), rect("B", 2560, 0, 1920, 1080)]

  function test_dropClosesGapsAndOverlaps_data() {
    return [
      { tag: "gap", x: 3100, y: 0, to: "2560,0" },
      { tag: "overlap", x: 2300, y: 10, to: "2560,0" },
      { tag: "lines up the lower edges", x: 2600, y: 350, to: "2560,360" },
      { tag: "between the edges", x: 2600, y: 180, to: "2560,180" },
      { tag: "left gives negative x", x: -2000, y: 20, to: "-1920,0" },
      { tag: "above gives negative y", x: 10, y: -1000, to: "0,-1080" },
      { tag: "not only corner to corner", x: 2700, y: -1300, to: "2496,-1080" }
    ]
  }

  function test_dropClosesGapsAndOverlaps(data) {
    const next = Model.drop(pair, 1, data.x, data.y, 48)
    compare(next[1].x + "," + next[1].y, data.to)
    compare(next[0].x + "," + next[0].y, "0,0")
    verify(Model.valid(next))
  }

  readonly property var row: [rect("A", 0, 0, 1000, 1000), rect("B", 1000, 0, 1000, 1000), rect("C", 2000, 0, 1000, 1000)]

  function test_droppingTheMiddleOneBackChangesNothing() {
    compare(places(Model.drop(row, 1, 1030, -20, 48)), "A 0,0 B 1000,0 C 2000,0")
  }

  function test_takingTheMiddleOneOutClosesTheGap() {
    compare(places(Model.drop(row, 1, 10, -1100, 48)), "A 0,0 B 0,-1000 C 1000,0")
  }

  function test_dropFillsACorner() {
    // Nearest is B's side alone, 90 pixels above A.
    const l = [rect("A", 0, 0, 2000, 1000), rect("B", -1000, -200, 1000, 2000), rect("C", 2000, 0, 1000, 1000)]
    compare(places(Model.drop(l, 2, 30, -1090, 100)), "A 0,0 B -1000,-200 C 0,-1000")
  }

  function test_everyDropIsValid() {
    // The profile's displays, dropped on a grid around and over the others.
    const r = Model.rects(profile)
    for (let i = 0; i < r.length; i++)
      for (let x = -5000; x <= 6000; x += 370)
        for (let y = -4000; y <= 4000; y += 410)
          if (!Model.valid(Model.drop(r, i, x, y, 100)))
            fail(i + " at " + x + "," + y + ": " + places(Model.drop(r, i, x, y, 100)))
  }

  function test_settleRepairsABrokenStart() {
    const gap = Model.settle([rect("A", 0, 0, 1000, 1000), rect("B", 1500, 0, 1000, 1000), rect("C", 400, 100, 1000, 1000)])
    verify(Model.valid(gap), places(gap))
    const twins = Model.settle([rect("A", 0, 0, 1000, 1000), rect("B", 0, 0, 1000, 1000)])
    verify(Model.valid(twins), places(twins))
  }

  function test_oneDisplayStays() {
    compare(places(Model.drop([rect("A", 5, 5, 10, 10)], 0, 99, 99, 0)), "A 5,5")
    compare(places(Model.hop([rect("A", 5, 5, 10, 10)], 0, 1, 0)), "A 5,5")
  }

  function test_arrowsMoveToTheNextSide() {
    compare(places(Model.hop(pair, 1, -1, 0)), "A 0,0 B -1920,0")
    compare(places(Model.hop(pair, 1, 0, -1)), "A 0,0 B 0,-1080")
    compare(places(Model.hop(pair, 1, 1, 0)), "A 0,0 B 2560,0", "nothing further right")
    compare(places(Model.hop(row, 2, -1, 0)), "A 0,0 B 1000,0 C -1000,0")
    compare(places(Model.hop(row, 1, -1, 0)), "A 0,0 B -1000,0 C 1000,0", "the gap closes")
  }

  function test_shiftArrowSlidesAlongTheEdge() {
    const next = Model.drop(pair, 1, pair[1].x, pair[1].y + 20, 0)
    compare(places(next), "A 0,0 B 2560,20")
  }

  function test_viewFitsEverything() {
    const r = Model.rects(profile), v = Model.view(r, 400, 200)
    for (const d of r) {
      verify(v.x + v.zoom * d.x >= 0 && v.x + v.zoom * (d.x + d.w) <= 400, d.name)
      verify(v.y + v.zoom * d.y >= 0 && v.y + v.zoom * (d.y + d.h) <= 200, d.name)
    }
  }

  function test_replies() {
    compare(Model.reply("previewing 15").seconds, 15)
    compare(Model.reply("kept home dock").message, "Saved as home dock.")
    verify(Model.reply("reverted timeout").message.indexOf("in time") > 0)
    verify(Model.reply("reverted displays changed").message.indexOf("disconnected") > 0)
    compare(Model.reply("noise"), null)
  }
}
