#!/usr/bin/env python3
"""A game's settings on its page (#6044), with a controller only: `.github/ci/check.py --test plugins/games/app/settings_test.py`.
The real window offscreen as in pad_test.py; `games settings` is a stand-in that answers what the test says and writes down what
was asked (config/hypr/scripts/games_settings_test.py has the real one)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pad_test  # noqa: E402
from pad_test import until  # noqa: E402


class Settings(pad_test.Window):
    def settings(self, **now):
        """What `games settings` answers from now on"""
        shown = {"id": "steam:1", "name": "Game 1", "waiting": False, "default": True, "options": "",
                 "proton": {"value": "", "linux": False, "choices": [{"id": "", "label": "Steam's choice"}, {"id": "ge", "label": "GE-Proton"}]},
                 "fps": {"value": 0, "choices": [0, 30, 60], "available": True},
                 "mangohud": {"value": False, "available": "yes", "install": ""}, **now}
        (self.root / "home/settings.json").write_text(json.dumps(shown))

    def row(self, name):
        return dict(self.read()["rows"]).get(name)

    def test_the_settings(self):
        """Each of the four and the way back, with the controller alone"""
        self.settings()
        self.press("right", "x")
        self.assertTrue(until(lambda: self.row("proton") == "Steam's choice"), self.read())
        self.assertEqual([r[0] for r in self.read()["rows"]], ["play", "proton", "fps", "mangohud", "options", "properties"])
        self.assertEqual(self.press("down", "a")["row"], "proton:", "on the one it has")
        self.assertEqual(self.press("right")["game"], "Game 1", "the choices stay")
        self.assertEqual(self.press("b")["row"], "proton", "back to the page")
        self.settings(proton={"value": "ge", "linux": False, "choices": [{"id": "ge", "label": "GE-Proton"}]}, default=False)
        self.press("a", "down", "a")
        self.assertTrue(until(lambda: self.row("proton") == "GE-Proton"), self.read())
        self.settings(fps={"value": 60, "choices": [0, 30, 60], "available": True}, default=False)
        self.press("down", "a", "down", "down", "a")
        self.assertTrue(until(lambda: self.row("fps") == "60 FPS"), self.read())
        self.settings(mangohud={"value": True, "available": "yes", "install": ""}, default=False)
        self.press("down", "a")
        self.assertTrue(until(lambda: self.row("mangohud") == "On"), self.read())
        self.settings()
        self.press("down", "down", "down")
        self.assertEqual(self.read()["row"], "reset")
        self.press("a")
        self.assertEqual(len(self.asked()), 3, "asked again first")
        self.press("a")
        self.assertTrue(until(lambda: self.row("reset") is None), self.read())
        self.assertEqual(self.asked(), [f"settings steam:1 {a} --json" for a in ("proton=ge", "fps=60", "mangohud=on", "reset")])
        self.no_errors()

    def test_launch_options_written_with_the_controller(self):
        self.settings(options="-x")
        self.press("right", "x")
        self.assertTrue(until(lambda: self.row("options") == "-x"), self.read())
        self.press("down", "down", "down", "down", "a")
        self.assertTrue(self.read()["typing"])
        # From q: w; a space; then - on the row of digits; that erased and written again; Save under it, on the last row
        self.press("right", "a", "y", "up", "left", "left", "left", "a", "x", "a")
        (self.root / "home/games.json").write_text(json.dumps({"games": [dict(g, size=5) for g in self.games]}))
        self.assertTrue(until(lambda: "5" in self.read()["facts"]), "a new list meanwhile")
        self.press("up", *["down"] * 4, "a")
        self.assertTrue(until(self.asked), self.read())
        self.assertEqual(self.asked(), ["settings steam:1 options=-xw - from=-x --json"])
        self.assertFalse(self.read()["typing"])

    def test_refused_shows_it_as_it_is_now(self):
        self.settings(options="refuse")
        self.press("right", "x")
        self.assertTrue(until(lambda: self.row("options") == "refuse"), self.read())
        self.press("down", "down", "down", "down", "a")
        self.settings(options="-steams")
        self.press("right", "right", "right", "down", "left", "a", *["down"] * 2, *["right"] * 4, "a")      # d, Save
        self.assertTrue(until(lambda: self.row("options") == "-steams"), self.read())
        self.assertEqual(self.asked(), ["settings steam:1 options=refused from=refuse --json"])

    def test_leaving_what_was_written_asks_once(self):
        self.settings()
        self.press("right", "x")
        self.assertTrue(until(lambda: self.row("options") == "None"), self.read())
        self.press("up", "down", "down", "down", "down", "a", "b")
        self.assertEqual((self.read()["typing"], self.read()["page"]), (False, True))
        self.press("a", "a", "b")
        self.assertTrue(self.read()["typing"])
        self.press("b")
        self.assertFalse(self.read()["typing"])
        self.assertEqual(self.asked(), [])

    def test_without_mangohud(self):
        self.settings(mangohud={"value": False, "available": "missing", "install": "sudo dnf install mangohud"})
        self.press("right", "x")
        self.assertTrue(until(lambda: self.row("mangohud") == "Not installed"), self.read())
        self.press("down", "down", "down", "a")
        self.assertEqual(self.asked(), [], "says how to get it, changes nothing")
        self.settings(mangohud={"value": False, "available": "no", "install": ""})
        self.press("b", "x")
        self.assertTrue(until(lambda: self.row("options") and self.row("mangohud") is None), self.read())


if __name__ == "__main__":
    unittest.main()
