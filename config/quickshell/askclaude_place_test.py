#!/usr/bin/env python3
"""Where Ask Claude's field sits (AskClaudePlace.js, #5486): `.github/ci/check.py --test
config/quickshell/askclaude_place_test.py`. Undragged it is at the bottom centre, lift px above the bottom bar (or the
screen's edge without one); a drag moves it by its offset, but never off the screen, and a card that grows upward
pushes it down rather than off the top. offsetOf() turns where a drag left it back into the offset that is saved, and
parse() reads the saved places, leaving out anything that isn't one.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as askclaude_unsure_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
JS = HERE / "AskClaudePlace.js"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Place
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = { place: {}, offset: {}, parse: {} }
            for (const [name, s] of Object.entries(%s)) out.place[name] = Place.place(s)
            for (const [name, c] of Object.entries(%s)) out.offset[name] = Place.offsetOf(c.s, c.x, c.y)
            for (const [name, t] of Object.entries(%s)) out.parse[name] = Place.parse(t)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

BASE = {"screenW": 1512, "screenH": 982, "bottomInset": 36, "w": 600, "h": 92, "lift": 18, "margin": 8,
        "off": {"x": 0, "y": 0}}


def s(**kw):
    return dict(BASE, **kw)


PLACES = {
    "centre": s(),
    "no_bar": s(bottomInset=0),
    "no_offset_given": {k: v for k, v in BASE.items() if k != "off"},
    "dragged": s(off={"x": -300, "y": -200}),
    "dragged_off_the_left": s(off={"x": -5000, "y": 0}),
    "dragged_off_the_right": s(off={"x": 5000, "y": 0}),
    "dragged_below_the_edge": s(off={"x": 0, "y": 500}),
    "dragged_up_then_grown": s(off={"x": 0, "y": -800}, h=600),
    "taller_than_the_screen": s(h=2000),
}
OFFSETS = {
    "at_the_centre": {"s": s(), "x": 456, "y": 836},
    "moved": {"s": s(), "x": 156, "y": 636},
}
SAVED = {
    "good": json.dumps({"DP-1": {"x": 12, "y": -40}, "eDP-1": {"x": 0.6, "y": -3.2}}),
    "broken": "{not json",
    "empty": "",
    "a_list": "[1, 2]",
    "bad_entries": json.dumps({"DP-1": {"x": "12", "y": 0}, "HDMI-A-1": None, "eDP-1": {"x": 3}, "DP-2": {"x": 1, "y": 2}}),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudePlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (JS.as_uri(), json.dumps(PLACES), json.dumps(OFFSETS), json.dumps(SAVED)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudePlace.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_undragged_it_is_at_the_bottom_centre_above_the_bar(self):
        self.assertEqual(self.out["place"]["centre"], {"x": 456, "y": 982 - 36 - 18 - 92})
        self.assertEqual(self.out["place"]["no_offset_given"], self.out["place"]["centre"])

    def test_without_the_bar_it_stands_on_the_screens_edge(self):
        self.assertEqual(self.out["place"]["no_bar"], {"x": 456, "y": 982 - 18 - 92})

    def test_a_drag_moves_it_by_its_offset(self):
        self.assertEqual(self.out["place"]["dragged"], {"x": 156, "y": 636})

    def test_it_never_leaves_the_screen(self):
        self.assertEqual(self.out["place"]["dragged_off_the_left"]["x"], 8)
        self.assertEqual(self.out["place"]["dragged_off_the_right"]["x"], 1512 - 600 - 8)
        self.assertEqual(self.out["place"]["dragged_below_the_edge"]["y"], 982 - 92 - 8)

    def test_a_card_grown_upward_is_pushed_down_rather_than_off_the_top(self):
        self.assertEqual(self.out["place"]["dragged_up_then_grown"]["y"], 8)

    def test_one_taller_than_the_screen_keeps_its_top_in_view(self):
        self.assertEqual(self.out["place"]["taller_than_the_screen"]["y"], 8)

    def test_where_a_drag_left_it_is_the_offset_saved(self):
        self.assertEqual(self.out["offset"]["at_the_centre"], {"x": 0, "y": 0})
        self.assertEqual(self.out["offset"]["moved"], {"x": -300, "y": -200})

    def test_saved_places_are_read_per_screen(self):
        self.assertEqual(self.out["parse"]["good"], {"DP-1": {"x": 12, "y": -40}, "eDP-1": {"x": 1, "y": -3}})

    def test_anything_unreadable_is_no_place(self):
        for name in ("broken", "empty", "a_list"):
            self.assertEqual(self.out["parse"][name], {}, name)
        self.assertEqual(self.out["parse"]["bad_entries"], {"DP-2": {"x": 1, "y": 2}})


if __name__ == "__main__":
    unittest.main()
