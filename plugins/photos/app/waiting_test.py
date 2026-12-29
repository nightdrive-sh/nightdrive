#!/usr/bin/env python3
"""Photos' page before its photos are there (#6228): that they are being read is said all along a slow opening and in no quick
one, that there are none only when the library has been gone through, and a large library doesn't hold the window up."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/photos/lib")]
import appkeys  # noqa: E402
import case  # noqa: E402
import sample  # noqa: E402
import waituntil  # noqa: E402

APP = "plugins/photos/app/"
COMMAND = 'Quickshell.shellDir + "/../bin/photos"'
# The window's `photos`: a command named in ~/hold waits until it no longer is, and ~/watch is a watch of the test's own
HELD = """#!/bin/sh
while grep -qx -- "$1" "$HOME/hold" 2>/dev/null; do sleep 0.05; done
[ "$1" = watch ] && [ -e "$HOME/watch" ] && exec sh "$HOME/watch"
exec "%s" "$@"
""" % (ROOT / "plugins/photos/bin/photos")
READING, NONE = "Reading your photos…", "No photos yet"
# What the page has said, though it was for a moment that no look at the window would catch
TOLD = '''    onShownChanged: if (shown) console.warn("SAID reading")
    onNoneChanged: if (none) console.warn("SAID none")
'''
PATIENCE = "property int patience: 400"
LARGE = '''        IpcHandler {
            target: "large"
            function prepare(n: int): int {
                const photos = Array.from({ length: n }, (_, i) => ({ file: "Trip/IMG_" + i + ".jpg", taken: "2026-01-01T12:00:00", width: 4, height: 3 }))
                const began = Date.now(), list = Rows.prepare(photos)
                return list.at.get(photos[n - 1].file) === n - 1 ? Date.now() - began : -1
            }
        }
'''


@unittest.skipUnless(appkeys.available() and case.READY, "needs Quickshell (qs), gdk-pixbuf2 and libgexiv2")
class Waiting(unittest.TestCase):
    def start(self, *photos, hold=(), patience=400, watch=None):
        def fill(home, env):
            (home / "Pictures").mkdir(exist_ok=True)
            for i, file in enumerate(photos):
                p = home / "Pictures" / file
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(sample.with_exif(sample.picture(80, 60), taken=f"2026:01:{i + 1:02} 12:00:00") + bytes([i]))
            (home / "photos").write_text(HELD)
            (home / "photos").chmod(0o755)
            if watch:
                (home / "watch").write_text(watch + "\nexec sleep 300\n")
            (home / "hold").write_text("\n".join(hold))
        store, empty, shell = ((ROOT / APP / f).read_text() for f in ("Store.qml", "GridEmpty.qml", "shell.qml"))
        place = "        IpcHandler {\n            target: \"photos\""
        for text, part in ((store, COMMAND), (empty, PATIENCE), (shell, place)):
            self.assertIn(part, text)
        line = f"property int patience: {patience}"
        self.app = appkeys.App(APP.rstrip("/"), fill, stand_ins={
            APP + "Store.qml": store.replace(COMMAND, 'Quickshell.env("HOME") + "/photos"', 1),
            APP + "GridEmpty.qml": empty.replace(PATIENCE, line + "\n" + TOLD, 1),
            APP + "shell.qml": 'import "Rows.js" as Rows\n' + shell.replace(place, LARGE + place, 1)}, stays=("photos watch", "photos.py watch"))
        self.addCleanup(self.app.close)

    def hold(self, *commands):
        new = self.app.home / "hold.new"        # whole or not at all, as it is read all the time
        new.write_text("\n".join(commands))
        new.replace(self.app.home / "hold")

    def state(self):
        try:
            return json.loads(self.app.call("photos", "state"))
        except ValueError:
            return {}

    def until(self, test):
        return waituntil.until(lambda: (s := self.state()) and test(s) and s, "the window as asked",
                               said=lambda: "the window: %s\n%s" % (self.state(), self.app.output()))

    def says(self, text):
        """The window shows the text, and what else it shows"""
        return waituntil.until(lambda: text in (t := self.app.ask({"keys": [], "quiet": 60})["texts"]) and t, "“%s”" % text,
                               said=lambda: "the window: %s\n%s" % (self.state(), self.app.output()))

    def said(self, what):
        return "SAID " + what in Path(self.app.root, "log").read_text(errors="replace")

    def test_a_slow_opening_says_it_all_along(self):
        self.start("a.jpg", "b.jpg", hold=("timeline", "watch"))
        self.says(READING)                          # no answer yet
        self.hold("watch")
        # The index's first answer has none, but it hasn't been gone through
        waituntil.until(lambda: self.app.call("photos", "state") and not self.asking("timeline"), "the first answer")
        self.assertNotIn(NONE, self.says(READING))
        self.assertTrue(self.state()["waiting"])
        self.hold()
        self.until(lambda s: s["count"] == 2 and not s["waiting"])
        self.assertFalse(self.said("none"))
        self.assertNotIn(READING, self.app.state()["texts"])

    def asking(self, command):
        for pid in self.app.busy():
            try:
                if command in Path("/proc", pid, "cmdline").read_bytes().decode().split("\0"):
                    return True
            except OSError:
                pass
        return False

    def test_a_quick_opening_says_nothing_of_it(self):
        # The moment before it is said is made long: a slow machine's quick opening may take more than the real one
        self.start("a.jpg", hold=("watch",), patience=60000)
        self.until(lambda s: not self.asking("timeline"))
        texts = self.app.ask({"keys": [], "quiet": 60})["texts"]
        self.assertNotIn(READING, texts)
        self.assertNotIn(NONE, texts)
        self.hold()
        self.until(lambda s: s["count"] == 1)
        self.assertFalse(self.said("reading") or self.said("none"))

    def test_an_empty_library_says_so_once_it_is_known(self):
        self.start(hold=("watch",))
        self.assertNotIn(NONE, self.says(READING))
        self.assertFalse(self.said("none"))
        self.hold()
        self.assertNotIn(READING, self.says(NONE))
        self.assertFalse(self.state()["waiting"])

    def test_the_other_views(self):
        self.start("a.jpg", "b.jpg", "Trip/c.jpg", hold=("folder", "trash"))
        self.until(lambda s: s["count"] == 3 and not s["reading"])
        for view in ("Trip", "Screenshots", "/trash"):
            self.app.call("photos", "view", view)
            self.says(READING)
            self.assertEqual(self.state()["count"], 0, view)       # nor the last view's photos under this one's name
            self.assertFalse(self.said("none"))
            self.app.call("photos", "view", "")
            self.until(lambda s: s["count"] == 3 and not s["waiting"])
        self.hold()
        self.app.call("photos", "view", "Trip")
        self.until(lambda s: s["count"] == 1 and not s["waiting"])
        self.app.call("photos", "view", "Screenshots")
        self.says("No screenshots")
        self.app.call("photos", "view", "/trash")
        self.says("Trash is empty")

    def test_a_scan_that_fails_says_why_in_each_view(self):
        """At its start, and with a part read"""
        for part in ("", """echo '{"changed": {"stamp": "1", "pending": 5}}'; """):
            with self.subTest(part=part):
                self.start(watch=part + "echo 'photos: the disk is full' >&2")
                self.says("the disk is full")
                self.app.call("photos", "view", "Screenshots")
                self.until(lambda s: s["view"] == "Screenshots" and not self.asking("folder"))
                texts = self.says("the disk is full")
                self.assertNotIn(READING, texts)
                self.assertFalse(self.said("none"))

    def test_an_index_made_anew_is_not_an_empty_library(self):
        # The watch had gone through another: the answer's stamp, from the time now, is far ahead of its word
        self.start(watch="""echo '{"changed": {"stamp": "1000000000000000000", "pending": 0}}'""")
        self.assertNotIn(NONE, self.says(READING))
        self.assertFalse(self.said("none"))

    def test_a_large_library_is_laid_out_at_once(self):
        """In Qt's own engine, whose Map took 5 s for these: node's has no such fault (rows_test)"""
        self.start("a.jpg")
        took = int(self.app.call("large", "prepare", 60000))
        self.assertTrue(0 <= took < 2000, took)


if __name__ == "__main__":
    unittest.main()
