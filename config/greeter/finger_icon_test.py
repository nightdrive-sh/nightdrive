#!/usr/bin/env python3
"""The fingerprint icon on the lock screen (#6230): `.github/ci/check.py --test config/greeter/finger_icon_test.py`.

LoginView.qml, FingerIcon.qml and FingerAuth.qml themselves run in Quickshell (offscreen), wired as lock.qml wires them,
with a fingerprint.py that says what the test writes to a file. No lock, no reader. What is seen: the icon only while
the reader waits, dim and still; red after a wrong finger; gone after too many; filled line by line at the right one
in the time the lock takes to open (#6257), and the lock told to open once by its own clocks, also when the icon isn't
full yet or can't be loaded."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quickshell/kit"))   # -I leaves the script's folder out
from waituntil import until  # noqa: E402

READER = """import os, time
at = 0
while True:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "says")) as f:
        lines = f.read().split("\\n")[:-1]
    for line in lines[at:]:
        print(line, flush=True)
    at = len(lines)
    time.sleep(0.02)
"""

SHELL = """
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var icon: null
    property var label: null
    property var logo: null
    property var error: null
    property int opened: 0
    property int changes: 0         // of the icon's drawing
    property string message: ""
    property string last: ""
    property real matchedAt: 0
    property int openedAfter: -1
    property real openedAt: -1      // how full the icon was then
    property bool inTurn: false     // seen half full, the first line done and the last not begun
    FingerAuth {
        id: auth
        wanted: true
        onMatched: root.matchedAt = Date.now()
        onOpened: { root.opened++; root.openedAfter = Date.now() - root.matchedAt; root.openedAt = root.icon ? root.icon.filled : -1 }
        onMissed: last => root.message = last ? "Too many tries, type the password" : "Not recognised, try again"
    }
    Connections { target: root.icon; function onFilledChanged() {
        root.changes++
        const n = root.icon.lines.length, f = root.icon.filled
        if (f > 0.4 && f < 0.6 && root.part(0) === 1 && root.part(n - 1) === 0) root.inTurn = true
    } }
    function part(index) {
        const all = []
        const walk = it => { for (const k of it.children) { if (k.part !== undefined && k.index === index) all.push(k); walk(k) } }
        walk(icon)
        return all.length ? all[0].part : -1
    }
    FloatingWindow {
        implicitWidth: 700; implicitHeight: 500
        LoginView {
            id: view
            anchors.fill: parent
            intro: false
            errorCommand: ["true"]
            message: root.message
            finger: auth.ready || auth.opening ? auth.name : ""
            fingerMatched: auth.opening
            fingerOpenMs: Number(Quickshell.env("ICON_MS")) || auth.openMs
            fingerMisses: auth.misses
        }
    }
    // Another screen's view, made after a wrong finger
    property bool plugged: false
    property bool pluggedRed: false
    property bool pluggedSeen: false
    Loader {
        id: plug
        active: root.plugged
        sourceComponent: LoginView {
            width: 700; height: 500; intro: false; errorCommand: ["true"]
            finger: view.finger; fingerMatched: view.fingerMatched; fingerMisses: view.fingerMisses
        }
    }
    function look(it) {
        for (const k of it.children) {
            if (k.filled !== undefined && k.misses !== undefined) { pluggedSeen = k.shown && k.misses > 0; if (k.red) pluggedRed = true }
            look(k)
        }
    }
    function find(it) {
        for (const k of it.children) {
            if (k.filled !== undefined && k.misses !== undefined) icon = k
            if (k.text === "PASSWORD?") label = k
            if (k.text && k.text[0] === "?") error = k
            if (k.pixelSize !== undefined && k.keepsCursor !== undefined) logo = k
            find(k)
        }
    }
    // Told once the file is whole: it grows in steps, and is there from the first
    function shoot(name) {
        view.grabToImage(r => console.info("SHOT " + name + (r.saveToFile(Quickshell.shellDir + "/" + name + ".png") ? " saved" : " not saved")))
    }
    Timer {
        running: true; repeat: true; interval: 20
        onTriggered: {
            root.find(view)
            const i = root.icon
            if (auth.misses > 0 && i && !i.red) root.plugged = true
            if (plug.item) root.look(plug.item)
            const s = JSON.stringify({ icon: i !== null, seen: i ? Math.round(i.opacity * 100) : 0, filled: i ? i.filled : -1, openedAt: root.openedAt, inTurn: root.inTurn,
                openMs: auth.openMs, iconMs: i ? i.fillMs + i.fullMs : -1, fillMs: i ? i.fillMs : -1,
                red: i ? i.red : false, matched: i ? i.matched : false, changes: root.changes, pluggedSeen: root.pluggedSeen, pluggedRed: root.pluggedRed, misses: auth.misses,
                opened: root.opened, openedAfter: root.openedAfter, label: root.label.mapToItem(view, 0, 0).y,
                logo: root.logo.mapToItem(view, 0, 0).y, logoEnd: root.logo.mapToItem(view, 0, root.logo.height).y,
                error: root.error ? root.error.mapToItem(view, 0, 0).y : -1, errorEnd: root.error ? root.error.mapToItem(view, 0, root.error.height).y : -1,
                iconY: i ? i.mapToItem(view, 0, 0).y : -1,
                x: i ? Math.round(i.mapToItem(view, i.width / 2, 0).x) : 0, size: i ? i.width : 0 })
            if (s !== root.last) { root.last = s; console.info("STATE" + s) }
        }
    }
    // A picture a moment after each state came, its colours settled
    property string state: !icon ? "" : icon.matched ? (icon.filled === 1 ? "matched" : "") : icon.red ? "missed" : !auth.ready ? "gone"
                         : icon.opacity === 1 ? "waiting" : ""
    onStateChanged: if (state) settle.restart()
    Timer { id: settle; interval: 400; onTriggered: root.shoot(root.state) }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Icon(unittest.TestCase):
    def start(self, name="Touch ID", icon=None, icon_ms=""):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name)
        for f in ("LoginView.qml", "NightdriveLogo.qml", "FingerAuth.qml", "FingerIcon.qml", "background.jpg"):
            shutil.copy(HERE / f, self.app)
        if icon is not None:
            (self.app / "FingerIcon.qml").write_text(icon)
        (self.app / "fingerprint.py").write_text(READER)
        (self.app / "says").write_text("")
        (self.app / "shell.qml").write_text(SHELL)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_LOCK_FINGER=name, ICON_MS=icon_ms)
        env.pop("WAYLAND_DISPLAY", None)
        self.log = open(self.app / "log", "w+")
        self.addCleanup(self.log.close)
        self.qs = subprocess.Popen(["qs", "-p", str(self.app)], env=env, stdout=self.log, stderr=subprocess.STDOUT)
        self.addCleanup(self.qs.wait)
        self.addCleanup(self.qs.terminate)
        self.until(lambda s: True, "the view")

    def said(self):
        return (self.app / "log").read_text()

    def state(self):
        lines = [x for x in self.said().split("\n")[:-1] if "STATE{" in x]
        return json.loads(lines[-1].split("STATE", 1)[1]) if lines else None

    def until(self, check, what):
        def look():
            s = self.state()
            return s if s and check(s) else None

        def alive():
            if self.qs.poll() is not None:
                raise AssertionError("qs ended:\n" + self.said())
        return until(look, what, alive=alive, said=self.said)

    def say(self, line):
        with open(self.app / "says", "a") as f:
            f.write(line + "\n")

    def shot(self, name):
        """The picture, whole. Two read while they were written were the same bytes, as they begin alike (#6251)."""
        self.until(lambda s: "SHOT %s saved\n" % name in self.said(), "the picture " + name)
        return (self.app / (name + ".png")).read_bytes()

    def test_waiting_wrong_right(self):
        self.start()
        before = self.state()
        self.assertFalse(before["icon"])            # nothing until the reader waits
        self.say("wait")
        s = self.until(lambda s: s["seen"] == 100, "the icon")
        self.assertEqual((s["label"], s["x"], s["size"]), (before["label"], 350, 32))
        icon_y = s["iconY"]
        waiting = self.shot("waiting")
        # Dim and still while it waits: nothing is filled, not by a new round of the reader's either
        self.say("wait")
        time.sleep(0.5)     # nothing is to come of it, so there is no state to wait for
        self.assertEqual((self.state()["changes"], self.state()["filled"]), (0, 0))
        self.say("miss")
        s = self.until(lambda s: s["red"], "red")
        self.assertEqual((s["misses"], s["opened"]), (1, 0))
        # The error line moves nothing: it comes between the logo and the prompt (#6235)
        self.assertEqual([s[k] for k in ("logo", "label", "iconY")], [before["logo"], before["label"], icon_y])
        self.assertLessEqual(s["logoEnd"], s["error"])
        self.assertLess(s["errorEnd"], s["label"])
        missed = self.shot("missed")
        self.until(lambda s: not s["red"] and s["seen"] == 100, "waiting again")
        s = self.until(lambda s: s["pluggedSeen"], "another screen's icon")
        self.assertFalse(s["pluggedRed"])           # the old miss isn't a new one there
        self.say("match")
        s = self.until(lambda s: s["opened"], "the lock to open")
        self.assertTrue(s["matched"])
        self.assertEqual((s["seen"], s["label"]), (100, before["label"]))
        self.assertEqual(s["openMs"], 450)
        self.assertGreaterEqual(s["openedAfter"], 400)
        # The icon's time is the lock's own, its last moment full. How full it was as the lock opened is only seen on a
        # GPU: a machine that stood still for a while may open by the second clock before a frame
        self.assertEqual(s["iconMs"], s["openMs"])
        self.assertLess(s["fillMs"], s["openMs"])
        self.until(lambda s: s["filled"] == 1, "the icon full")
        matched = self.shot("matched")              # past the second clock too
        # Offscreen draws without a GPU, where the matched icon's glow (MultiEffect) leaves it out of the picture: that it
        # is white is known here by its state alone. With one it is drawn (seen in the sandbox, #6251)
        self.assertEqual(len({waiting, missed, matched}), 3)
        self.assertEqual(self.state()["opened"], 1)

    def test_too_many_and_back(self):
        self.start("Fingerprint")
        self.say("wait")
        self.until(lambda s: s["seen"] == 100, "the icon")
        self.say("locked")
        s = self.until(lambda s: s["seen"] == 0, "the icon gone")
        self.assertEqual((s["opened"], s["matched"], s["misses"]), (0, False, 0))
        self.shot("gone")
        self.say("wait")                            # the reader back (a sleep)
        self.assertEqual(self.until(lambda s: s["seen"] == 100, "the icon again")["changes"], 0)

    def test_opens_by_its_own_clock(self):
        """An icon far slower than the lock: it opens all the same, and the lines are seen to fill one by one"""
        self.start(icon_ms="6000")
        self.say("wait")
        self.until(lambda s: s["seen"] == 100, "the icon")
        self.say("match")
        s = self.until(lambda s: s["opened"], "the lock to open")
        self.assertLess(s["openedAt"], 1)
        self.until(lambda s: s["inTurn"], "half full, in turn")
        self.assertEqual(self.until(lambda s: s["filled"] == 1, "the icon full")["opened"], 1)

    def test_no_reader(self):
        self.start("")
        self.say("wait")
        time.sleep(0.5)
        self.assertFalse(self.state()["icon"])

    def test_opens_with_a_broken_icon(self):
        self.start(icon="import QtQuick\nNoSuchThing {}\n")
        self.say("wait")
        self.say("match")
        self.assertFalse(self.until(lambda s: s["opened"], "the lock to open")["icon"])


class Installed(unittest.TestCase):
    def test_the_lock_tells_its_time(self):
        """Every view the lock makes is given its opening time, or the icon would fill in one of its own"""
        lock = (HERE / "lock.qml").read_text()
        self.assertGreater(lock.count("fingerMatched: fingerAuth.opening"), 0)
        self.assertEqual(lock.count("fingerOpenMs: fingerAuth.openMs"), lock.count("fingerMatched: fingerAuth.opening"))

    def test_the_greeter_gets_every_part(self):
        """A file of the login view that install.sh doesn't copy leaves the greeter without it"""
        installs = (HERE / "install.sh").read_text()
        for name in ("LoginView.qml", "NightdriveLogo.qml", "FingerIcon.qml", "FocusedScreen.qml", "startup-sound.sh"):
            self.assertIn('"$here/%s"' % name, installs)


if __name__ == "__main__":
    unittest.main()
