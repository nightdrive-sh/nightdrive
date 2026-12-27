#!/usr/bin/env python3
"""What Ask Claude about this window attaches (#6104): `.github/ci/check.py --test
config/quickshell/askclaude_capture_test.py`.

The window's picture under its title, never the clipboard or the selection by itself; again over the same window the
new picture takes the earlier one's place, another window's comes beside it, and what you attached yourself stays.
AskClaudePanel runs in Quickshell offscreen with askclaude_footer_test's stub session and the real ask-claude.d/draft.py,
on gatherings made up here (send-capture's folder) in a throwaway runtime folder."""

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

DRAFT = HERE.parent / "hypr/scripts/ask-claude.d/draft.py"

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 700
        AskClaudePanel { id: p; width: 600; maxHeight: 600 }
        readonly property string dir: Quickshell.env("CAPTURES")
        property var out: ({})
        function all(it, test, acc) {
            for (const k of it.children) { if (test(k)) acc.push(k); all(k, test, acc) }
            return acc
        }
        function capture() { return all(p, k => k.offerText !== undefined && k.takeOffer !== undefined, [])[0] }
        function look() {
            return p.pieces.files.map(f => ({ label: f.label || f.name, path: f.path, image: f.image, menu: f.menu === true }))
        }
        function menuOf(i) { return w.capture().others(i).map(r => r.id) }
        property var steps: [
            [50, () => { p.dropFiles([w.dir + "/own.png"]) }],
            [500, () => { out.result = p.attach(w.dir + "/a") }],
            [900, () => { out.first = w.look(); out.firstMenu = w.menuOf(1); p.attach(w.dir + "/a") }],
            [900, () => { out.again = w.look(); p.attach(w.dir + "/b") }],
            [900, () => { out.other = w.look(); p.attach(w.dir + "/a") }],
            // Another part chosen from the ▾, then run once more: the picture is back in its place
            [900, () => { out.back = w.look(); w.capture().take("clipboard", 1) }],
            [900, () => { out.instead = w.look(); p.attach(w.dir + "/a") }],
            [900, () => { out.insteadAgain = w.look(); out.noPicture = p.attach(w.dir + "/none") }],
            [900, () => { out.afterNoPicture = w.look() }],
            // Hyper Space's offer of the clipboard's picture, taken: yours, so the next run leaves it
            [10, () => { p.pieces.files = []; out.offer = p.offer(w.dir + "/pic"); out.offerText = w.capture().offerText
                         out.offerMenu = w.menuOf(-1); w.capture().takeOffer() }],
            [900, () => { out.taken = w.look(); p.attach(w.dir + "/pic") }],
            [900, () => { out.takenThenAbout = w.look() }],
            // A file you dropped, and the same one chosen as the window's selected file: yours stays both times
            [10, () => { p.pieces.files = []; p.dropFiles([w.dir + "/own.png"]) }],
            [500, () => { p.attach(w.dir + "/files") }],
            [700, () => { w.capture().take("files", 1) }],
            [700, () => { out.twice = w.look(); p.attach(w.dir + "/files") }],
            [700, () => { out.twiceAgain = w.look(); w.capture().take("files", 1) }],
            [700, () => { w.capture().take("clipboard", 1) }],
            [700, () => { out.twiceInstead = w.look()
                          // The folder has another window's by now, which never reached here
                          w.capture().dir = w.dir + "/b"; out.stale = w.capture().current(1) }],
            [100, () => { out.staleRow = w.look() }],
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


def gathering(folder, wid, title, shot=True, clip="text"):
    """What send-capture leaves for a window, with something on the clipboard. All at one address: a closed
    window's goes to a new one, so it doesn't tell them apart (id does)."""
    folder.mkdir()
    if shot:
        (folder / "window.png").write_bytes(b"\x89PNG " + title.encode())
    (folder / ("clipboard.txt" if clip == "text" else "clipboard.png")).write_text("copied words")
    (folder / "meta.json").write_text(json.dumps(
        {"addr": "abc", "id": wid, "class": "app", "title": title, "files": 0, "primary": 0, "clip": clip, "clipChars": 12, "shot": shot}))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeAboutThisWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            app = tmp / "app"
            app.mkdir()
            gathering(tmp / "a", "a1", "Mail")
            gathering(tmp / "b", "b2", "Notes")
            gathering(tmp / "none", "c3", "Maps", shot=False)
            gathering(tmp / "pic", "d4", "Deck", clip="image")
            gathering(tmp / "files", "e5", "Files")
            meta = json.loads((tmp / "files/meta.json").read_text())
            (tmp / "files/meta.json").write_text(json.dumps({**meta, "files": 1}))
            (tmp / "files/files").write_text(f"{tmp}/own.png\n")
            (tmp / "own.png").write_bytes(b"\x89PNG own")
            # The session's script is ask-claude: only its draft is needed here
            script = tmp / "ask-claude"
            script.write_text(f'#!/bin/bash\nshift\nexec python3 -I "{DRAFT}" "$@"\n')
            script.chmod(0o755)
            # The notification that nothing was attached, kept here rather than shown
            (tmp / "bin").mkdir()
            notify = tmp / "bin/notify-send"
            notify.write_text(f'#!/bin/bash\necho "$*" >>"{tmp}/notify.log"\n')
            notify.chmod(0o755)
            session = footer.SESSION.replace('"/bin/true"', json.dumps(str(script)))
            assert session != footer.SESSION
            stubs = {"shell.qml": SHELL, "AskClaudeSession.qml": session, "AskClaudeReady.qml": footer.READY}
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
            run_dir = tmp / "run"
            run_dir.mkdir(mode=0o700)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", CAPTURES=str(tmp),
                       XDG_RUNTIME_DIR=str(run_dir), PATH=f"{tmp}/bin:{os.environ['PATH']}")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
            log = run.stdout + run.stderr
            found = re.search(r"RESULT (\{.*\})", log)
            if not found:
                raise AssertionError("AskClaudePanel didn't run:\n" + log[-4000:])
            cls.r = json.loads(found.group(1))
            said = tmp / "notify.log"
            cls.said = said.read_text() if said.exists() else ""

    def labels(self, step):
        return [f["label"] for f in self.r[step]]

    def test_the_windows_picture_under_its_title(self):
        self.assertEqual(self.r["result"], "ok")
        self.assertEqual(self.labels("first"), ["own.png", "Mail"])
        self.assertTrue(self.r["first"][1]["image"])

    def test_the_clipboard_waits_in_the_menu(self):
        self.assertTrue(self.r["first"][1]["menu"])
        self.assertEqual(self.r["firstMenu"], ["clipboard"])

    def test_again_replaces_it_with_a_new_picture(self):
        self.assertEqual(self.labels("again"), ["own.png", "Mail"])
        self.assertNotEqual(self.r["again"][1]["path"], self.r["first"][1]["path"])

    def test_another_window_beside_it(self):
        self.assertEqual(self.labels("other"), ["own.png", "Mail", "Notes"])
        # The folder has the latest window's parts only: the earlier piece can't change to them
        self.assertEqual([f["menu"] for f in self.r["other"]], [False, False, True])

    def test_the_first_window_again_keeps_the_others(self):
        self.assertEqual(self.labels("back"), ["own.png", "Mail", "Notes"])

    def test_a_part_chosen_instead_gives_way_too(self):
        self.assertEqual(self.labels("instead"), ["own.png", "Clipboard · 12 characters", "Notes"])
        self.assertEqual(self.labels("insteadAgain"), ["own.png", "Mail", "Notes"])

    def test_no_picture_attaches_nothing_and_says_so(self):
        self.assertEqual(self.r["noPicture"], "ok")   # the menu has the rest
        self.assertEqual(self.labels("afterNoPicture"), ["own.png", "Mail", "Notes"])
        self.assertIn("no picture of Maps", self.said)

    def test_a_file_you_attached_stays_though_the_window_has_it_too(self):
        self.assertEqual(self.labels("twice"), ["own.png", "own.png"])
        self.assertEqual(self.labels("twiceAgain"), ["own.png", "Files"])
        self.assertEqual(self.labels("twiceInstead"), ["own.png", "Clipboard · 12 characters"])

    def test_another_windows_parts_never_go_under_this_ones_name(self):
        self.assertFalse(self.r["stale"])
        self.assertFalse(self.r["staleRow"][1]["menu"])

    def test_hyper_space_offers_as_before(self):
        self.assertEqual((self.r["offer"], self.r["offerText"]), ("ok", "Attach the picture on the clipboard"))
        self.assertEqual(self.r["offerMenu"], ["screenshot"])
        self.assertEqual(len(self.r["taken"]), 1)
        self.assertEqual(self.labels("takenThenAbout"), [self.r["taken"][0]["label"], "Deck"])


if __name__ == "__main__":
    unittest.main()
