#!/usr/bin/env python3
"""Displays's own keys (#5705), beside appkeys_test.py: what each asks of hypr/scripts/arrange, whose stand-in writes it
down, so no key reaches a real screen."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/displays")]
import appkeys  # noqa: E402
import appkeys_test as shared  # noqa: E402

ARRANGE = """#!/usr/bin/python3
import sys
if sys.argv[2:]:
    with open(__file__ + ".asked", "a") as f:
        f.write(" ".join(sys.argv[2:]) + "\\n")
print(open(__file__ + ".json").read())
"""
# Two displays, then a virtual screen on the desk and one put away
SCREENS = [{**shared.SCREENS[0], **s} for s in (
    {}, {"id": "TEST-1", "x": 1500, "main": False},
    {"id": "PAD", "x": 3000, "main": False, "kind": "virtual"},
    {"id": "AWAY", "x": 4500, "main": False, "kind": "virtual", "away": True})]


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("config/displays", self.fill, shared.Displays.STUBS)
        self.addCleanup(self.app.close)
        self.app.until(lambda s: any("looks like" in t for t in s["texts"]))

    def fill(self, home, env):
        shared.Displays.fill(home, env)
        self.arrange = home / ".config/hypr/scripts/arrange"
        self.arrange.write_text(ARRANGE)
        Path(str(self.arrange) + ".json").write_text(json.dumps({"screens": SCREENS}))

    def asked(self, screen, key):
        """What key asks for with that screen picked."""
        log = Path(str(self.arrange) + ".asked")
        log.unlink(missing_ok=True)
        self.app.call("displays", "select", screen)
        self.app.press(key)
        return log.read_text().splitlines() if log.exists() else []

    def test_keys(self):
        ways = {"Left": "left", "Right": "right", "Up": "above", "Down": "below"}
        for key, side in ways.items():
            for held in ("", "shift+"):
                self.assertEqual(self.asked("TEST-1", held + key), ["step TEST-1 " + side], held + key)
            for held in ("ctrl+", "alt+"):       # the desktop's (#5667)
                self.assertEqual(self.asked("TEST-1", held + key), [], held + key)
            self.assertEqual(self.asked("AWAY", key), ["side AWAY right"], key)
        for screen, m, a in (("TEST-1", ["main TEST-1"], []), ("PAD", [], ["away PAD"]), ("AWAY", [], ["side AWAY right"])):
            self.assertEqual(self.asked(screen, "m"), m, screen)
            self.assertEqual(self.asked(screen, "a"), a, screen)
        # Tab picks: the arrow then moves the one it came to
        for key, to in (("Tab", "PAD"), ("ctrl+Tab", "PAD"), ("shift+Tab", "TEST-0"), ("ctrl+shift+Tab", "TEST-0")):
            self.app.call("displays", "select", "TEST-1")
            self.app.press(key)
            log = Path(str(self.arrange) + ".asked")
            log.unlink(missing_ok=True)
            self.app.press("Left")
            self.assertEqual(log.read_text().splitlines(), ["step %s left" % to], key)

    def test_sheet_takes_a_key(self):
        self.assertTrue(self.app.press("?")["sheet"])
        self.assertEqual(self.asked("TEST-1", "Left"), [])
        self.assertFalse(self.app.state()["sheet"])

    def test_close(self):
        self.app.press("Escape")
        self.assertFalse(self.app.running())


if __name__ == "__main__":
    unittest.main()
