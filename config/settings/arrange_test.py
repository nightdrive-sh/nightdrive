#!/usr/bin/env python3
"""Displays › Arrange displays, Settings' view of the screens (#5723, before it an app of its own: #5705): what each of its
keys asks of hypr/scripts/arrange and display, whose stand-ins write it down, so no key reaches a real screen."""
# verify-scans: config/settings/displays/*.qml config/settings/shell.qml config/settings/ViewPane.qml
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/settings")]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import testhome  # noqa: E402

# Two displays, then a virtual screen on the desk and one put away
SCREENS = [{**testhome.SCREENS[0], **s} for s in (
    {}, {"id": "TEST-1", "name": "Screen 1", "x": 1500, "main": False},
    {"id": "PAD", "name": "Pad", "x": 3000, "main": False, "kind": "virtual"},
    {"id": "AWAY", "name": "Phone", "x": 4500, "main": False, "kind": "virtual", "away": True})]

# A key's repeats, which QtTest has none of
HELD = """
    IpcHandler { target: "held"; function left(times: int): void { for (let i = 0; i < times; i++) view.own["←"]({ isAutoRepeat: i > 0 }) } }
}
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Arrange(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("config/settings", self.fill, testhome.STUBS)
        self.addCleanup(self.app.close)
        self.app.until(lambda s: s["rows"])
        self.open()
        self.app.until(lambda s: any("looks like" in t for t in s["texts"]) and s["rows"])

    @staticmethod
    def fill(home, env):
        testhome.fill(home, env)
        testhome.screens(home, SCREENS)

    def open(self, what="", row="arrange-displays"):
        self.app.call("settings", "openView", "displays", row, what)

    def asked(self, screen, *keys, of="arrange"):
        """What the keys ask for with that screen picked."""
        self.open(screen)
        self.app.until(lambda s: any("looks like" in t for t in s["texts"]))
        testhome.asked(self.app.home, of)
        self.app.press(*keys)
        return testhome.asked(self.app.home, of)

    def test_keys(self):
        ways = {"Left": "left", "Right": "right", "Up": "above", "Down": "below"}
        for key, side in ways.items():
            for held in ("", "shift+"):
                self.assertEqual(self.asked("TEST-1", held + key), ["step TEST-1 " + side], held + key)
            self.assertEqual(self.asked("AWAY", key), ["side AWAY right"], key)
        for key in ("ctrl+Left", "ctrl+Right", "alt+Up", "alt+Down"):       # the desktop's (#5667)
            self.assertEqual(self.asked("TEST-1", key), [], key)
        for screen, m, a in (("TEST-1", ["main TEST-1"], []), ("PAD", [], ["away PAD"]), ("AWAY", [], ["side AWAY right"])):
            self.assertEqual(self.asked(screen, "m"), m, screen)
            self.assertEqual(self.asked(screen, "a"), a, screen)
        # Tab picks: the arrow then moves the one it came to
        for key, to in (("Tab", "PAD"), ("ctrl+Tab", "PAD"), ("shift+Tab", "TEST-0"), ("ctrl+shift+Tab", "TEST-0")):
            self.assertEqual(self.asked("TEST-1", key, "Left"), (["side AWAY right"] if to == "AWAY" else ["step %s left" % to]), key)

    def test_the_picked_screens_settings(self):
        # Automatic is in use: ⏎ on it asks for nothing
        self.assertEqual(self.asked("TEST-1", "j", "Return", of="display"), [])
        self.assertEqual(self.asked("TEST-1", "j", "j", "j", "Return", of="display"), ["mode TEST-1 1920x1080 --keep"])
        self.assertEqual(self.asked("TEST-1", "G", "k", "o", of="display"), ["rate TEST-1 120 --keep"])
        self.assertEqual(self.asked("TEST-1", "Return", of="display"), [])       # none picked yet

    def test_a_row_opens_at_its_part(self):
        for row, text in (("resolution", "Automatic"), ("scale", "Looks like 2560 × 1440"), ("refresh-rate", "Automatic")):
            self.open(row=row)
            s = self.app.until(lambda s: appkeys_case.row_pick(s) >= 0)
            self.assertIn(text, s["rows"][appkeys_case.row_pick(s)]["text"], row)
            self.assertIn("Arrange displays", s["texts"])
            s = self.app.press("Escape")            # and back on the row it was opened from
            self.assertIn({"refresh-rate": "Refresh rate"}.get(row, row.capitalize()), s["rows"][appkeys_case.row_pick(s)]["text"])

    def test_sheet_takes_a_key(self):
        self.open("TEST-1")
        self.assertTrue(self.app.press("?")["sheet"])
        self.assertIn("Arrange displays", " ".join(self.app.state()["texts"]))
        testhome.asked(self.app.home, "arrange")
        self.assertFalse(self.app.press("Left")["sheet"])
        self.assertEqual(testhome.asked(self.app.home, "arrange"), [])

    def test_back(self):
        for key in ("Escape", "h"):
            self.open()
            s = self.app.press(key)
            self.assertIn("Arrange displays", s["rows"][appkeys_case.row_pick(s)]["text"], key)
            self.assertIn("Displays", s["texts"])

    def test_a_move_outlives_the_view(self):
        arrange = self.app.home / ".config/hypr/scripts/arrange"
        arrange.write_text(arrange.read_text().replace("import json, sys", "import json, sys, time\ntime.sleep(0.4)"))
        self.assertEqual(self.asked("TEST-1", "Left", "Down", "h"), ["step TEST-1 left", "step TEST-1 below"])

    def test_steps_pressed_during_a_read_all_go(self):
        """The 3 s read of the screens holds back what is asked meanwhile, and only the last of it went: ← ↓ moved the screen
        down alone (#6214)."""
        arrange, reads = self.app.home / ".config/hypr/scripts/arrange", self.app.home / "reads"
        arrange.with_suffix(".new").write_text(arrange.read_text().replace(
            "import json, sys", "import json, sys, time\nif len(sys.argv) == 2:\n    open(%r, 'w').close()\n    time.sleep(1.5)" % str(reads)))
        arrange.with_suffix(".new").chmod(0o755)
        arrange.with_suffix(".new").replace(arrange)
        self.open("TEST-1")
        testhome.asked(self.app.home, "arrange")
        reads.unlink(missing_ok=True)
        end = time.monotonic() + 30
        while not reads.exists() and time.monotonic() < end:
            time.sleep(0.02)
        self.app.press("Left", "Down", "Right")
        self.assertEqual(testhome.asked(self.app.home, "arrange"), ["step TEST-1 left", "step TEST-1 below", "step TEST-1 right"])

    def test_a_held_arrow_stops_when_let_go(self):
        """Its repeats come faster than the steps are done: they don't wait in a row to go on after it."""
        self.app.close()
        view = "config/settings/displays/ArrangeView.qml"
        text = (ROOT / view).read_text()
        self.app = appkeys.App("config/settings", self.fill, testhome.STUBS, stand_ins={view: "import Quickshell.Io\n" + text[:text.rindex("}")] + HELD})
        self.addCleanup(self.app.close)
        self.app.until(lambda s: s["rows"])
        self.open("TEST-1")
        self.app.until(lambda s: any("looks like" in t for t in s["texts"]))
        testhome.asked(self.app.home, "arrange")
        self.app.call("held", "left", 20)
        self.app.state()
        self.assertEqual(testhome.asked(self.app.home, "arrange"), ["step TEST-1 left"])

    def test_search_over_it(self):
        s = self.app.press("/", *"night light")
        self.assertIn("Night light", s["rows"][0]["text"])
        s = self.app.press("Escape")                # the view again
        self.assertTrue(any("looks like" in t for t in s["texts"]))


if __name__ == "__main__":
    unittest.main()
