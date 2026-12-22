#!/usr/bin/env python3
"""Claude's question card by the keys (#5392): `.github/ci/check.py --test config/quickshell/kit/permitkeys_test.py`.

The kit's ClaudeThread with its ClaudePermit card runs in Quickshell offscreen, the keys given to the card's key():
- ↓ j and ↑ k go from option to option; ↓ past the last button goes to the message field (Other), ↑ from the first
  back to the window, and ↑ in the empty field comes back to the last button; a held ↓ stops at the last.
- One question, one choice: ⏎ answers with the framed option.
- A multiple choice: Space picks and unpicks the framed option, ⏎ answers with what is picked.
- Send with nothing picked in a multiple choice answers it "None of these" (#5737); a single choice left open keeps
  Send from sending, and ⏎ on an option still goes on to a multiple choice with nothing picked.
- Two questions: ⏎ on the first picks it and goes on to the second's first option, ⏎ there answers both.
- Allow and Deny: ⏎ presses nothing, Space does.
- A card longer than its pane (#5678) stays between the title and the field and scrolls: each framed button is in
  sight, the last one shows the card's end, and a new ask starts from the top. A short one is as high as its content."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 620; implicitHeight: 600
        AppLook { id: look }
        ClaudeOutbox { id: box }
        property var answers: []
        property int leaves: 0
        ClaudeThread {
            id: t; anchors.fill: parent; c: look; hasSession: true; where: "a"; outbox: box
            onAnswered: (allow, chosen, request) => w.answers = w.answers.concat([[allow, chosen]])
            onLeave: w.leaves++
        }
        function find(it, test) {
            for (const k of it.children) {
                if (test(k)) return k
                const f = find(k, test)
                if (f) return f
            }
            return null
        }
        function opts(...l) { return l.map(x => ({ label: x })) }
        function ev(key, text) { return { key: key, text: text || "", modifiers: 0, isAutoRepeat: false } }
        function press(card, key, text) { return card.key(ev(key, text)) }
        function fresh(card, ask) { t.ask = null; t.ask = ask; card.failed(); w.answers = [] }
        Timer {
            running: true; interval: 50
            onTriggered: {
                const out = {}
                const card = w.find(t, k => typeof k.reply === "function" && k.sending !== undefined)
                let toField = 0
                card.toField.connect(() => toField++)

                // One question, three options
                w.fresh(card, { tool: "AskUserQuestion", id: "1", input: { questions: [{ question: "Which?", options: w.opts("A", "B", "C") }] } })
                out.took = t.focusCard()
                const path = [card.keyAt]
                w.press(card, Qt.Key_Down); path.push(card.keyAt)
                w.press(card, 0, "j"); path.push(card.keyAt)
                w.press(card, 0, "k"); path.push(card.keyAt)
                w.press(card, Qt.Key_Up); path.push(card.keyAt)
                out.path = path
                w.press(card, Qt.Key_Up)
                out.upFromFirst = w.leaves      // the window takes the keys back (offscreen has no active focus to watch)
                t.focusCard()
                w.press(card, Qt.Key_Down); w.press(card, Qt.Key_Down)
                card.key({ key: 0, text: "j", modifiers: 0, isAutoRepeat: true })     // held: stays on the last
                out.heldStays = { keyAt: card.keyAt, toField: toField }
                w.press(card, Qt.Key_Down)
                out.pastLast = { keyAt: card.keyAt, toField: toField }
                // Back from the field: its last button (↑ in the empty field calls this)
                out.backIn = card.takeKeys(true) ? card.keyAt : -1
                t.focusCard(); w.press(card, Qt.Key_Down); w.press(card, Qt.Key_Return)
                out.single = w.answers

                // A multiple choice: Space picks two, ⏎ sends them
                w.fresh(card, { tool: "AskUserQuestion", id: "2", input: { questions: [{ question: "Which?", multiSelect: true, options: w.opts("A", "B", "C") }] } })
                t.focusCard()
                w.press(card, Qt.Key_Space); w.press(card, Qt.Key_Down); w.press(card, Qt.Key_Down)
                w.press(card, Qt.Key_Space); w.press(card, Qt.Key_Space); w.press(card, Qt.Key_Space)  // C picked, unpicked, picked
                out.multiPicked = card.picked
                out.multiBeforeEnter = w.answers.length
                w.press(card, Qt.Key_Return)
                out.multi = w.answers

                // Four multiple choices, the last left empty, and Send (#5737)
                const many = n => ({ question: "Q" + n, multiSelect: true, options: w.opts("A" + n, "B" + n) })
                const sendKey = () => { card.keyAt = card.actionAt("send"); w.press(card, Qt.Key_Space) }
                w.fresh(card, { tool: "AskUserQuestion", id: "2b", input: { questions: [1, 2, 3, 4].map(many) } })
                t.focusCard()
                w.press(card, Qt.Key_Return)
                out.enterGoesOn = { keyAt: card.keyAt, answers: w.answers.length }
                card.pick(1, "A2"); card.pick(1, "B2"); card.pick(2, "B3")
                sendKey()
                out.oneEmpty = w.answers
                w.fresh(card, { tool: "AskUserQuestion", id: "2c", input: { questions: [many(1)] } })
                t.focusCard(); sendKey()
                out.onlyEmpty = w.answers
                // A single choice beside it left open: Send waits for it
                w.fresh(card, { tool: "AskUserQuestion", id: "2d", input: { questions: [{ question: "One?", options: w.opts("A", "B") }, many(2)] } })
                t.focusCard(); sendKey()
                out.singleOpen = { answers: w.answers.length, sending: card.sending }
                card.pick(0, "B"); sendKey()
                out.singlePicked = w.answers

                // Two questions: ⏎ picks the first and goes on, ⏎ on the second answers both
                w.fresh(card, { tool: "AskUserQuestion", id: "3", input: { questions: [
                    { question: "One?", options: w.opts("A", "B") }, { question: "Two?", options: w.opts("X", "Y") }] } })
                t.focusCard()
                w.press(card, Qt.Key_Down); w.press(card, Qt.Key_Return)
                out.twoAfterFirst = { keyAt: card.keyAt, answers: w.answers.length }
                w.press(card, Qt.Key_Down); w.press(card, Qt.Key_Return)
                out.two = w.answers

                // Allow and Deny: ⏎ presses nothing; ↓ to Deny, Space denies
                w.fresh(card, { tool: "Bash", id: "4", input: { command: "ls" } })
                t.focusCard()
                w.press(card, Qt.Key_Return)
                out.permitEnter = w.answers.length
                w.press(card, 0, "j"); w.press(card, Qt.Key_Space)
                out.permit = w.answers

                // Five long questions: laid out first, then walked through by the keys
                out.short = { height: card.height, whole: w.scrollOf(card).contentHeight + 2, scrolls: w.scrollOf(card).scrolls }
                w.fresh(card, { tool: "AskUserQuestion", id: "5", input: { questions: [1, 2, 3, 4, 5].map(n => ({
                    question: "Question " + n + "\n\n- one\n- two\n- three\n- four", options: w.opts("A" + n, "B" + n) })) } })
                w.out = out; w.card = card
                walk.start()
            }
        }
        property var out: null
        property var card: null
        function scrollOf(card) { return w.find(card, k => k.scrolls !== undefined) }
        Timer {
            id: walk
            interval: 300
            onTriggered: {
                const out = w.out, card = w.card, view = w.scrollOf(card)
                const top = card.mapToItem(t, 0, 0).y
                out.long = { top: top, bottom: top + card.height, scrolls: view.scrolls }
                t.focusCard()
                const seen = () => { const y = view.framed.mapToItem(view, 0, 0).y; return y >= 0 && y + view.framed.height <= view.height }
                const down = [seen()], up = []
                for (let i = 1; i < card.keyButtons.length; i++) { w.press(card, Qt.Key_Down); down.push(seen()) }
                out.atEnd = Math.abs(view.contentY + view.height - view.contentHeight) < 1
                for (let i = 1; i < card.keyButtons.length; i++) { w.press(card, Qt.Key_Up); up.push(seen()) }
                out.seen = { down: down, up: up }
                out.backAtTop = view.contentY
                card.takeKeys(true)
                w.fresh(card, { tool: "AskUserQuestion", id: "6", input: { questions: [{ question: "Which?", options: w.opts("A") }] } })
                out.freshTop = view.contentY
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
    }
}
'''

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PermitKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").mkdir()
            for f in HERE.iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml", "Spin.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_up_and_down_go_from_option_to_option(self):
        self.assertTrue(self.r["took"])
        self.assertEqual(self.r["path"], [0, 1, 2, 1, 0])

    def test_up_from_the_first_goes_back_to_the_window(self):
        self.assertEqual(self.r["upFromFirst"], 1)

    def test_down_past_the_last_goes_to_the_field(self):
        self.assertEqual(self.r["pastLast"], {"keyAt": -1, "toField": 1}, "the field has the keys, the card none")

    def test_a_held_key_stops_at_the_last_button(self):
        self.assertEqual(self.r["heldStays"], {"keyAt": 2, "toField": 0})

    def test_the_card_takes_the_keys_back_at_its_last_button(self):
        self.assertEqual(self.r["backIn"], 2)

    def test_enter_answers_one_question(self):
        self.assertEqual(self.r["single"], [[True, ["B"]]])

    def test_space_picks_in_a_multiple_choice_and_enter_sends(self):
        self.assertEqual(self.r["multiPicked"], [["A", "C"]])
        self.assertEqual(self.r["multiBeforeEnter"], 0, "Space only picks")
        self.assertEqual(self.r["multi"], [[True, ["A, C"]]])

    def test_send_answers_an_empty_multiple_choice(self):
        self.assertEqual(self.r["oneEmpty"], [[True, ["A1", "A2, B2", "B3", "None of these"]]])
        self.assertEqual(self.r["onlyEmpty"], [[True, ["None of these"]]])

    def test_send_waits_for_a_single_choice(self):
        self.assertEqual(self.r["singleOpen"], {"answers": 0, "sending": False})
        self.assertEqual(self.r["singlePicked"], [[True, ["B", "None of these"]]])

    def test_enter_on_an_option_goes_on_to_an_empty_multiple_choice(self):
        self.assertEqual(self.r["enterGoesOn"], {"keyAt": 2, "answers": 0})

    def test_enter_goes_on_to_the_next_open_question(self):
        self.assertEqual(self.r["twoAfterFirst"], {"keyAt": 2, "answers": 0})
        self.assertEqual(self.r["two"], [[True, ["B", "Y"]]])

    def test_allow_and_deny_take_space_only(self):
        self.assertEqual(self.r["permitEnter"], 0)
        self.assertEqual(self.r["permit"], [[False, []]])

    def test_a_short_card_is_as_high_as_its_content(self):
        self.assertFalse(self.r["short"]["scrolls"])
        self.assertAlmostEqual(self.r["short"]["height"], self.r["short"]["whole"], delta=1)

    def test_a_long_card_stays_in_its_pane(self):
        long = self.r["long"]
        self.assertTrue(long["scrolls"])
        self.assertGreater(long["top"], 40, "under the pane's title")
        self.assertLess(long["bottom"], 600 - 14 - 46, "over the field")

    def test_the_framed_button_is_in_sight(self):
        self.assertEqual(self.r["seen"], {"down": [True] * 11, "up": [True] * 10})
        self.assertTrue(self.r["atEnd"], "the last button shows the card's end")
        self.assertEqual(self.r["backAtTop"], 0)
        self.assertEqual(self.r["freshTop"], 0, "a new ask from its start")


if __name__ == "__main__":
    unittest.main()
