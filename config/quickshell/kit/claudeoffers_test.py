#!/usr/bin/env python3
"""The keys in Claude's proposal cards stay on their change as the proposals change (#5775):
`.github/ci/check.py --test config/quickshell/kit/claudeoffers_test.py`.

ClaudeOfferCards with ClaudeOfferCard, as Calendar's and Files', in Quickshell (offscreen): another card goes before the
keys', the keys' last row goes, or their card."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

QUICKSHELL = Path(__file__).resolve().parent.parent

SHELL = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot { FloatingWindow {
    id: win
    implicitWidth: 400; implicitHeight: 600; visible: true
    AppLook { id: look }
    property var out: ({})
    property var accepted: []
    function offer(id, n) { return { id: id, items: Array.from({ length: n }, (_, i) => ({ n: i + 1, state: "open", title: id + (i + 1) })) } }
    function without(o, n) { return { id: o.id, items: o.items.filter(i => i.n !== n) } }
    ClaudeOfferCards {
        id: cards
        width: 400
        c: look
        acts: QtObject {
            property string busy: ""
            function accept(offer, items) { win.accepted = win.accepted.concat(items.map(i => i.title)) }
            function drop(offer, which) {}
        }
        cardType: Component { ClaudeOfferCard { c: look; look: i => ({ glyph: "x", title: i.title, lines: [] }) } }
        onLeave: { win.out.left = true; other.forceActiveFocus() }
    }
    Item { id: other }
    property var steps: [
        () => { cards.offers = [offer("a", 1), offer("b", 2)] },
        () => { cards.takeKeys(); cards.step(-1); cards.offers = [cards.offers[1]] },          // on b2; a goes
        () => { out.cardBefore = [cards.keyCard, cards.keyRow]; cards.press()
                cards.offers = [offer("c", 3)]; },                                              // b goes: the keys with it
        () => { cards.takeKeys(); cards.step(-1); cards.offers = [without(cards.offers[0], 3)] },   // on c3, which goes
        () => { out.lastRow = [cards.keyCard, cards.keyRow]; cards.press(); cards.step(1); out.thenButtons = cards.keyRow
                cards.step(-1); cards.offers = [without(cards.offers[0], 1)] },                 // on c2; c1 goes
        () => { out.oneLeft = cards.keyRow; cards.press() },
    ]
    property int at: 0
    Timer {
        interval: 80; running: true; repeat: true
        onTriggered: {
            if (win.at < win.steps.length) { win.steps[win.at++](); return }
            win.out.accepted = win.accepted
            console.warn("RESULT " + JSON.stringify(win.out)); Qt.quit()
        }
    }
} }
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Offers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):
                Path(tmp, name).symlink_to(QUICKSHELL / name)
            Path(tmp, "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=40)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        if not found:
            raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
        cls.out = json.loads(found.group(1))

    def test_a_card_before_the_keys_goes(self):
        self.assertEqual(self.out["cardBefore"], ["b", 1])

    def test_the_keys_card_goes(self):
        self.assertTrue(self.out.get("left"))

    def test_the_last_row_goes(self):
        self.assertEqual((self.out["lastRow"], self.out["thenButtons"]), (["c", 1], -1))

    def test_enter_accepts_the_change_the_keys_are_on(self):
        self.assertEqual((self.out["oneLeft"], self.out["accepted"]), (0, ["b2", "c2", "c2"]))


if __name__ == "__main__":
    unittest.main()
