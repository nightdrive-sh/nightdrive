#!/usr/bin/env python3
"""When Ask Claude's field folds away under a conversation (#5487, #5584): `.github/ci/check.py --test
config/quickshell/askclaude_fold_test.py`.

Once Claude has answered the field folds away, even with the clipboard's picture offered or pieces attached: they wait
in it, unchanged, for the next request, and a key (reply) brings it back with them. Words, a dictation and what is
missing (its button waits for you) hold it out; so does a drop, an attach and pieces back from a turn that didn't start,
which you just put there. AskClaudePanel runs in Quickshell offscreen with askclaude_footer_test's stub session and
AskClaudeReady; what it shows comes back as JSON."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # -I leaves the script's folder out
import askclaude_footer_test as footer  # noqa: E402  the stub session, AskClaudeReady and preview

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 700
        AskClaudePanel { id: p; width: 600; maxHeight: 600 }
        readonly property var s: AskClaudeSession
        readonly property string offerDir: Quickshell.env("FOLD_OFFER")
        readonly property string dropFile: Quickshell.env("FOLD_DROP")
        property var out: ({})
        function all(it, test, acc) {
            for (const k of it.children) { if (test(k)) acc.push(k); all(k, test, acc) }
            return acc
        }
        // AskClaudeCapture: what is offered above the field
        function capture() { return all(p, k => k.offerText !== undefined && k.takeOffer !== undefined, [])[0] }
        function look() {
            return { folded: p.folded, pieces: p.pieces.files.length, offer: w.capture().offerText }
        }
        // Claude's turn: sent, worked, answered
        function answer() { s.busy = true; p.field.begin("again"); p.send("again") }
        property var steps: [
            [50, () => { s.entries = [{ kind: "you", text: "first" }, { kind: "text", text: "An answer." }] }],
            [300, () => { out.answered = w.look() }],
            // Hyper Space offered the clipboard's picture, and a piece is in the field: neither holds it out
            [10, () => { out.offerResult = p.offer(w.offerDir); p.pieces.files = ["/tmp/a.png"] }],
            [300, () => { out.offered = w.look() }],
            // A key brings it back, with the piece and the offer as they were
            [10, () => p.reply()],
            [300, () => { out.replied = w.look() }],
            // The next turn: it folds as it goes, and stays folded once answered, the offer still there
            [10, () => { w.answer() }],
            [500, () => { s.busy = false }],
            [300, () => { out.afterTurn = w.look() }],
            [10, () => { p.pieces.files = ["/tmp/b.png"] }],
            [300, () => { out.pieceAfterTurn = w.look() }],
            // Words hold it out, and it stays out once they're deleted
            [10, () => { p.field.begin("typed") }],
            [100, () => { out.typed = w.look(); p.field.begin("") }],
            [100, () => { out.deleted = w.look() }],
            [10, () => { w.answer() }],
            [500, () => { s.busy = false }],
            [300, () => { out.folded2 = w.look() }],
            // What is missing waits for its button
            [10, () => { AskClaudeReady.missing = "tools" }],
            [100, () => { out.needs = w.look(); AskClaudeReady.missing = "" }],
            [100, () => { out.needsGone = w.look() }],
            // A drop is yours: the field comes out to show it
            [10, () => { out.dropResult = p.dropFiles([w.dropFile]) }],
            [100, () => { out.dropped = w.look() }],
            [10, () => { w.answer() }],
            [500, () => { s.busy = false }],
            [300, () => { out.folded3 = w.look() }],
            // Pieces back from a turn that didn't start: out, to be sent again
            [10, () => { s.piecesReturned(["/tmp/c.png"]) }],
            [100, () => { out.returned = w.look() }],
            [10, () => { w.answer() }],
            [500, () => { s.busy = false }],
            [300, () => { out.folded4 = w.look() }],
            // Opened again on the conversation: out, to write in (#5508)
            [10, () => { p.opened() }],
            [300, () => { out.opened = w.look() }],
        ]
        property int at: 0
        Timer {
            running: true; interval: 300
            onTriggered: {
                if (w.at < w.steps.length) {
                    w.steps[w.at++][1]()
                    interval = w.at < w.steps.length ? w.steps[w.at][0] : 50
                    restart()
                    return
                }
                console.warn("RESULT " + JSON.stringify(w.out))
                Qt.quit()
            }
        }
    }
}
'''

PICTURE = "Attach the picture on the clipboard"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeFold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            # What send-capture gathers with a picture on the clipboard
            offer = Path(tmp) / "offer"
            offer.mkdir()
            (offer / "meta.json").write_text(json.dumps({"clip": "image", "files": 0, "primary": 0}))
            drop = Path(tmp) / "dropped.txt"
            drop.write_text("a file\n")
            stubs = {"shell.qml": SHELL, "AskClaudeSession.qml": footer.SESSION, "AskClaudeReady.qml": footer.READY}
            for f in HERE.iterdir():
                if f.name not in stubs and f.name != "kit" and not f.name.endswith("_test.py"):
                    (app / f.name).symlink_to(f)
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(footer.PREVIEW)
            for name, text in stubs.items():
                (app / name).write_text(text)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", FOLD_OFFER=str(offer), FOLD_DROP=str(drop))
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudePanel didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_folds_once_answered(self):
        self.assertTrue(self.r["answered"]["folded"])

    def test_an_offer_and_pieces_dont_hold_it_out(self):
        self.assertEqual(self.r["offerResult"], "ok")
        self.assertEqual(self.r["offered"], {"folded": True, "pieces": 1, "offer": PICTURE})

    def test_a_key_brings_it_back_with_them(self):
        self.assertEqual(self.r["replied"], {"folded": False, "pieces": 1, "offer": PICTURE})

    def test_folds_after_the_next_turn_with_the_offer_still_there(self):
        self.assertEqual(self.r["afterTurn"], {"folded": True, "pieces": 0, "offer": PICTURE})
        self.assertTrue(self.r["pieceAfterTurn"]["folded"])

    def test_words_hold_it_out(self):
        self.assertFalse(self.r["typed"]["folded"])
        self.assertFalse(self.r["deleted"]["folded"], "deleted words don't fold it under the hand")
        self.assertTrue(self.r["folded2"]["folded"])

    def test_what_is_missing_holds_it_out(self):
        self.assertFalse(self.r["needs"]["folded"])
        self.assertTrue(self.r["needsGone"]["folded"])

    def test_a_drop_brings_it_out(self):
        self.assertTrue(self.r["dropResult"])
        self.assertFalse(self.r["dropped"]["folded"])
        self.assertTrue(self.r["folded3"]["folded"])

    def test_pieces_back_from_a_turn_bring_it_out(self):
        self.assertFalse(self.r["returned"]["folded"])
        self.assertTrue(self.r["folded4"]["folded"])

    def test_opening_brings_it_out(self):
        self.assertFalse(self.r["opened"]["folded"])


if __name__ == "__main__":
    unittest.main()
