import QtQuick
import QtQuick.Window
import QtTest
import Quickshell
import "lock"
import "lock/LockModel.js" as Model

ShellRoot {
  id: test
  property int phase: 0
  property int ticks: 0
  TestCase { id: keys; when: false }
  function check(value, message) {
    if (!value) { console.error("FAIL: " + message); Qt.exit(1) }
  }
  Window {
    id: window
    visible: true
    width: 900; height: 700
    color: "#100b19"
    LockView {
      id: view
      anchors.fill: parent
      onKey: (name, text) => { view.lockState = Model.key(view.lockState, name, text).state }
      onWake: view.lockState = Object.assign({}, view.lockState, {prompt:true})
    }
    Item { id: other; activeFocusOnTab: true }
  }
  Window { id: otherWindow; width: 100; height: 100 }
  Timer {
    interval: 50; running: true; repeat: true
    onTriggered: {
      test.check(++test.ticks < 200, "timed out at phase " + test.phase)
      switch (test.phase) {
      case 0:
        const font = keys.findChild(view, "lockFontLoader")
        test.check(font.status !== FontLoader.Error, "Departure Mono did not load")
        if (font.status !== FontLoader.Ready) return
        const clock = keys.findChild(view, "lockClockTime")
        test.check(clock.text.split("\n").length === 3, "the lock clock is not ASCII")
        test.check(/^\d\d:\d\d$/.test(clock.Accessible.name), "the lock clock has no plain time label")
        // The lock hides the pointer; it has nothing to point at.
        test.check(keys.findChild(view, "lockPointer").cursorShape === Qt.BlankCursor, "the pointer shows on the lock")
        other.forceActiveFocus()
        test.check(!view.activeFocus, "fixture did not remove focus")
        keys.mouseClick(view, 450, 350)
        test.check(view.activeFocus, "click did not restore keyboard focus")
        keys.keyClick(Qt.Key_A)
        test.check(view.lockState.password === "a", "typing after click")
        keys.keyClick(Qt.Key_Backspace)
        test.check(view.lockState.password === "", "Backspace after click")
        test.phase++
        break
      case 1:
        other.forceActiveFocus()
        keys.keyClick(Qt.Key_Tab)
        test.check(view.activeFocus, "Tab did not reach password handler")
        keys.keyClick(Qt.Key_B)
        test.check(view.lockState.password === "b", "typing after Tab")
        keys.keyClick(Qt.Key_Escape)
        test.check(view.lockState.password === "", "Escape must clear password")
        other.forceActiveFocus()
        otherWindow.visible = true
        otherWindow.requestActivate()
        test.phase++
        break
      case 2:
        if (!otherWindow.active) return
        window.requestActivate()
        test.phase++
        break
      case 3:
        if (!window.active) return
        test.check(view.activeFocus, "activation did not reclaim keyboard focus")
        keys.keyClick(Qt.Key_C)
        test.check(view.lockState.password === "c", "typing after activation")
        // Fingerprint unlock (#93): no line without a reader, a hint with
        // one, and after a wrong password the hint stays, under the message.
        var fp = keys.findChild(view, "lockFingerprint")
        var msg = keys.findChild(view, "lockMessage")
        test.check(!fp.visible, "a fingerprint line shows without a reader")
        view.fingerprint = "ready"
        test.check(fp.visible && fp.text.indexOf("fingerprint") > 0, "no fingerprint hint with a reader")
        var saved = view.lockState
        view.lockState = Object.assign({}, view.lockState, {message: "That did not work. Try again."})
        view.fingerprint = "nomatch"
        test.check(msg.visible && fp.visible && fp.text.indexOf("not recognised") > 0, "a wrong finger shows nothing after a wrong password")
        test.check(fp.y >= msg.y + msg.height, "the fingerprint line overlaps the password message")
        view.lockState = saved
        view.fingerprint = "off"
        test.phase++
        break
      case 4:
        // Past 16 characters the bullets stop; a "+N" at the field's right
        // edge counts the rest, clear of the bullets, and hides while the
        // password is checked (#352).
        view.lockState = Model.initial()
        var over = keys.findChild(view, "lockOverflow")
        var bullets = keys.findChild(view, "lockBullets")
        for (var i = 0; i < 16; i++) keys.keyClick(Qt.Key_A)
        test.check(view.lockState.password.length === 16, "sixteen keys did not all register")
        test.check(!over.visible, "the overflow sign shows at 16 characters")
        for (var j = 0; j < 4; j++) keys.keyClick(Qt.Key_A)
        test.check(view.lockState.password.length === 20, "keys past 16 did not register")
        test.check(over.visible && over.text === "+4", "no +4 after 20 characters: " + over.text)
        test.check(over.x >= bullets.x + bullets.width, "the overflow sign overlaps the bullets")
        view.lockState = Object.assign({}, view.lockState, {checking: true})
        test.check(!over.visible, "the overflow sign shows while checking")
        test.phase++
        break
      case 5:
        // The still shows in place of the loop, never under it, where it
        // flashed before the first decoded frame.
        view.lockState = Model.initial()
        view.still = Qt.resolvedUrl("lock/lockup-dark.png")
        test.check(keys.findChild(view, "lockStill").visible, "the still does not show without motion")
        view.video = "file://" + Quickshell.env("LOCK_TEST_VIDEO")
        view.animate = true
        test.check(!keys.findChild(view, "lockStill").visible, "the still shows under the loop")
        test.phase++
        break
      case 6:
        // A loop that cannot play leaves the still.
        view.video = "file:///nonexistent/loop.webm"
        test.phase++
        break
      case 7:
        if (!keys.findChild(view, "lockStill").visible) return
        console.log("PASS: lock focus")
        Qt.quit()
        break
      }
    }
  }
}
