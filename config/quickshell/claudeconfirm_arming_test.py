#!/usr/bin/env python3
"""Claude's confirmation card counts only a deliberate answer (ClaudeConfirm.qml, #4760):
`.github/ci/check.py --test config/quickshell/claudeconfirm_arming_test.py`.

The real card runs in Quickshell offscreen, with Typing and AskClaudeSession stubbed so the test says when the typing
pauses and whether the conversation shows the card. Real keys (QtTest's) go to it:
- Enter before the typing pauses, or within armDelay of the card taking the keyboard, doesn't allow; after it, it does.
- Esc denies.
- A card longer than the screen isn't allowed before it has been scrolled to its end.
- Shown in the conversation, a pause starts the key timer; the conversation leaving view within armDelay mustn't let
  that timer arm Enter on the full card, and the card taking the keyboard later arms it only armDelay after that."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Typing's stand-in: no hyprctl; the test calls paused() itself. Each registers so the test can find the active one
TYPING = """import QtQuick
Item {
    property bool active: false
    signal paused()
    function reset() {}
    Component.onCompleted: AskClaudeSession.typings.push(this)
}
"""

# Only what ClaudeConfirm.qml uses: card, and inlineTarget() saying where the conversation shows it
SESSION = """pragma Singleton
import QtQuick
import Quickshell
Singleton {
    property var card: null
    property var typings: []
    property var target: null
    function inlineTarget(r) { return target }
}
"""

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
ShellRoot {
    id: root
    property var out: ({})
    property var steps: []
    property int at: 0
    ClaudeConfirm { id: card }
    QtObject { id: convo; property bool viewing: true }
    TestEvent { id: ev }

    function req(id, fields) {
        const path = Quickshell.env("CONFIRM_DIR") + "/" + id + ".json"
        writer.path = path
        writer.setText(JSON.stringify({ id: id, title: "Send an email", source: "Claude", tool: "mail_send",
                                        glyph: "mail", fields: fields, timeout: 60 }))
        return path
    }
    function typing() { return AskClaudeSession.typings.find(t => t.active) }
    function key(k) { ev.keyClick(k, Qt.NoModifier, -1) }
    function verdict(id) { return card.verdicts[id] || (card.open ? "pending" : "none") }
    function note(name, v) { out[name] = v }
    readonly property var short: [{ label: "To", text: "dana@example.org" }]
    readonly property var long: [{ label: "Text", long: true,
                                   text: Array.from({ length: 300 }, (_, i) => "line " + i).join("\n") }]

    FileView { id: writer; blockWrites: true; atomicWrites: false }

    // [wait ms, what to do]: run one after another on real timers, as the card's own run
    Component.onCompleted: steps = [
        // A: not before the pause, not right after the grab, then yes
        [50,  () => { AskClaudeSession.target = null; card.show(req("a", short)) }],
        [50,  () => { note("a_grabbed_before_pause", card.grabbed); key(Qt.Key_Return) }],
        [900, () => { key(Qt.Key_Return); note("a_before_pause", verdict("a")); typing().paused() }],
        [50,  () => { note("a_grabbed", card.grabbed); key(Qt.Key_Return); note("a_right_after_grab", verdict("a")) }],
        [800, () => { key(Qt.Key_Return); note("a_after_delay", verdict("a")) }],
        // B: Esc denies
        [50,  () => card.show(req("b", short))],
        [50,  () => { typing().paused() }],
        [50,  () => { key(Qt.Key_Escape); note("b_escape", verdict("b")) }],
        // C: a long card waits for its end
        [50,  () => card.show(req("c", long))],
        [50,  () => { typing().paused() }],
        [800, () => { note("c_seen_all_at_start", card.seenAll); key(Qt.Key_Return); note("c_unscrolled", verdict("c"))
                      for (let i = 0; i < 400; i++) key(Qt.Key_Down) }],
        [100, () => { note("c_seen_all", card.seenAll); key(Qt.Key_Return); note("c_scrolled", verdict("c")) }],
        // D: in the conversation, a pause, out of view within armDelay, then the grab
        [50,  () => { convo.viewing = true; AskClaudeSession.target = convo; card.show(req("d", short))
                      note("d_inlined", card.inlined) }],
        [50,  () => { typing().paused() }],                 // the conversation's pause starts keyTimer
        [300, () => { convo.viewing = false; note("d_uninlined", !card.inlined) }],
        [700, () => { note("d_armed_before_grab", card.keyArmed); typing().paused() }],   // past the old timer
        [50,  () => { note("d_grabbed", card.grabbed); note("d_armed_at_grab", card.keyArmed)
                      key(Qt.Key_Return); note("d_enter_at_grab", verdict("d")) }],
        [400, () => { note("d_armed_400", card.keyArmed) }],
        [500, () => { note("d_armed_900", card.keyArmed); key(Qt.Key_Return); note("d_after_delay", verdict("d")) }],
    ]
    Timer {
        id: stepper
        running: root.steps.length > 0
        interval: root.at < root.steps.length ? root.steps[root.at][0] : 1
        onTriggered: {
            if (root.at >= root.steps.length) { console.warn("RESULT " + JSON.stringify(root.out)); Qt.quit(); return }
            try { root.steps[root.at][1]() } catch (e) { root.out.error = String(e) + " at step " + root.at }
            root.at++
            restart()
        }
    }
    Timer { running: true; interval: 20000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
}
'''


def as_floating(qml):
    """Offscreen has no layer shell (no PanelWindow backend): the same card as a FloatingWindow, without the
    layer-shell lines. Only the window type changes; every line of the arming logic is the card's own."""
    out = qml.replace("\nPanelWindow {", "\nFloatingWindow {", 1)
    out = "\n".join(line for line in out.splitlines()
                    if not line.lstrip().startswith(("WlrLayershell.", "exclusionMode:")))
    if out.count("FloatingWindow {") != 1:
        raise AssertionError("ClaudeConfirm.qml is no longer a PanelWindow: update as_floating()")
    return out


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ClaudeConfirmArming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            (app / "ClaudeConfirm.qml").write_text(as_floating((HERE / "ClaudeConfirm.qml").read_text()))
            for name in ("ClaudeConfirmField.qml", "DialogHead.qml", "Theme.qml", "Icons.qml", "kit"):   # kit: its buttons (#4917)
                (app / name).symlink_to(HERE / name)
            (app / "Typing.qml").write_text(TYPING)
            (app / "AskClaudeSession.qml").write_text(SESSION)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", CONFIRM_DIR=tmp)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("the card didn't run:\n" + log)
        cls.out = json.loads(found.group(1))
        cls.log = log
        if "error" in cls.out:
            raise AssertionError(cls.out["error"] + "\n" + log)

    def test_enter_waits_for_the_pause_and_the_delay(self):
        self.assertFalse(self.out["a_grabbed_before_pause"], "the card took the keyboard from someone typing")
        self.assertEqual(self.out["a_before_pause"], "pending", "Enter allowed before the typing paused")
        self.assertTrue(self.out["a_grabbed"])
        self.assertEqual(self.out["a_right_after_grab"], "pending", "Enter allowed as the card took the keyboard")
        self.assertEqual(self.out["a_after_delay"], "allow")

    def test_escape_denies(self):
        self.assertEqual(self.out["b_escape"], "deny")

    def test_long_card_waits_for_its_end(self):
        self.assertFalse(self.out["c_seen_all_at_start"], "the long card fit on the screen: the test proves nothing")
        self.assertEqual(self.out["c_unscrolled"], "pending", "a long card was allowed before its end was seen")
        self.assertTrue(self.out["c_seen_all"])
        self.assertEqual(self.out["c_scrolled"], "allow")

    def test_conversation_pause_does_not_arm_the_full_card(self):
        self.assertTrue(self.out["d_inlined"], "the card wasn't shown in the conversation: the test proves nothing")
        self.assertTrue(self.out["d_uninlined"])
        self.assertFalse(self.out["d_armed_before_grab"], "the conversation's key timer armed the full card")
        self.assertTrue(self.out["d_grabbed"])
        self.assertFalse(self.out["d_armed_at_grab"], "Enter counted as soon as the card took the keyboard")
        self.assertEqual(self.out["d_enter_at_grab"], "pending")
        self.assertFalse(self.out["d_armed_400"])
        self.assertTrue(self.out["d_armed_900"])
        self.assertEqual(self.out["d_after_delay"], "allow")


if __name__ == "__main__":
    unittest.main()
