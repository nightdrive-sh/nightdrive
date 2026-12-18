#!/usr/bin/env python3
"""A held d in the window (app/WindowKeys.qml, Actions.qml) trashes one print, and its toast keeps the Undo (#4790):
`.github/ci/check.py --test plugins/forge/lib/keys_test.py`. Qt makes a held key's repeats itself, which testwin's keys
can't, so the key events are given to WindowKeys.handle() here, against a slow stand-in for nightforge."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
SHELL = """
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var acts: []
    property var toasts: []
    property var gone: []                   // trashed ids, so the list's current one moves on as nightforge's would
    QtObject {
        id: store
        property var prints: [{ id: "a", name: "A" }, { id: "b", name: "B" }, { id: "c", name: "C" }]
        // As in Store.qml, the list shows a trashed one until it is read again: a list read after each change
        readonly property var current: prints[0] || null
        property string picked: ""
        function find(id) { return prints.find(p => p.id === id) || null }
        // Answers 150 ms later, as AppCli does one call after another: a second trash of an id fails
        function act(args, then, otherwise) {
            root.acts = root.acts.concat([args.join(" ")])
            const fails = args[0] === "trash" && root.gone.indexOf(args[1]) >= 0
            later.queue.push(() => {
                if (fails) { root.toasts = root.toasts.concat(["error"]); if (otherwise) otherwise(); return }
                if (args[0] === "trash") root.gone = root.gone.concat([args[1]])
                if (then) then({ name: args[1], trashed: args[1] + ".1" })
                later.queue.push(() => { prints = prints.filter(p => root.gone.indexOf(p.id) < 0) })
            })
            if (!later.running) later.start()
        }
    }
    Timer {
        id: later
        property var queue: []
        interval: 150; repeat: true
        onTriggered: { if (queue.length) queue.shift()(); if (!queue.length) stop() }
    }
    QtObject {
        id: app
        property string view: "library"
        property bool pageOpen: false
        property bool inSidebar: false
        property var views: [{ id: "library" }]
        function gone(id) {}
    }
    QtObject {
        id: toast
        property var last: null
        function show(text, o) { last = o || null; root.toasts = root.toasts.concat([text + (o && o.action ? " [" + o.action + "]" : "")]) }
    }
    Actions { id: actions; app: app; store: store; toast: toast; prompt: null; stopper: null }
    QtObject { id: marks; property int count: 0; property var prints: [] }
    WindowKeys {
        id: keys
        app: app; store: store; draft: null; actions: actions; marks: marks
        library: null; history: null; page: null; templates: null; templatePage: null; designs: null
    }
    function key(k, t, repeat) { keys.handle({ key: k, text: t, modifiers: Qt.NoModifier, isAutoRepeat: repeat, accepted: false }) }
    Timer {
        property var steps: %(steps)s
        property int i: 0
        running: true; repeat: true; interval: 1
        onTriggered: {
            if (i < steps.length) { interval = Math.max(1, steps[i]() || 1); i++; return }
            if (later.running) { interval = 50; return }
            console.warn("RESULT " + JSON.stringify({ acts: root.acts, toasts: root.toasts, gone: root.gone,
                undo: !!(toast.last && toast.last.action) }))
            Qt.quit()
        }
    }
}
"""
D = "root.key(Qt.Key_D, 'd', %s)"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class HeldKeys(unittest.TestCase):
    def run_steps(self, *steps):
        """What was sent, toasted and trashed: each step is JavaScript, and the ms to wait after it."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Actions.qml", "WindowKeys.qml", "FilePicker.qml", "Theme.qml", "Icons.qml", "kit"):
                os.symlink(os.path.realpath(os.path.join(APP, name)), os.path.join(tmp, name))
            code = "[%s]" % ", ".join("() => { %s; return %d }" % s for s in steps)
            with open(os.path.join(tmp, "shell.qml"), "w", encoding="ascii") as f:
                f.write(SHELL % {"steps": code})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            r = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=40)
            found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
            self.assertTrue(found, r.stdout + r.stderr)
            return json.loads(found.group(1))

    def test_a_held_d_trashes_one(self):
        # Repeats every 30 ms (a key's repeat rate), past the first answer, when the list has moved on to b
        repeats = [(D % "true", 30)] * 12
        r = self.run_steps((D % "false", 30), *repeats)
        self.assertEqual((r["acts"], r["gone"]), (["trash a"], ["a"]))
        self.assertEqual((r["toasts"], r["undo"]), (["Moved a to the trash [Undo]"], True))

    def test_a_trash_on_its_way_isnt_sent_again(self):
        twice = "actions.trash(store.find('a')); actions.trash(store.find('a'))"
        r = self.run_steps((twice, 1))
        self.assertEqual((r["acts"], r["toasts"]), (["trash a"], ["Moved a to the trash [Undo]"]))

    def test_one_that_failed_can_be_tried_again(self):
        # The id is free again once its answer came, an error too
        r = self.run_steps(("root.gone = ['a']; actions.trash(store.find('a'))", 300), ("actions.trash(store.find('a'))", 1))
        self.assertEqual((r["acts"], r["toasts"]), (["trash a", "trash a"], ["error", "error"]))

    def test_a_press_before_the_list_is_read_again(self):
        # The trash's answer has come (150 ms), the list read hasn't (300 ms): a is still on show
        r = self.run_steps((D % "false", 220), (D % "false", 1))
        self.assertEqual((r["acts"], r["toasts"]), (["trash a"], ["Moved a to the trash [Undo]"]))

    def test_separate_presses_trash_each(self):
        r = self.run_steps((D % "false", 400), (D % "false", 400))
        self.assertEqual(r["acts"], ["trash a", "trash b"])


if __name__ == "__main__":
    unittest.main()
