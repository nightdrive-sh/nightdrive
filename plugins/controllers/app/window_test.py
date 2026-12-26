#!/usr/bin/env python3
"""Controllers' window itself (#5756), offscreen on made-up data: a knob gets a Home Assistant light by the keys alone and
the settings have it (what the service and sync follow), undo and reset, a change from elsewhere, and what the service's
state shows. No service runs and no device is touched."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "config/quickshell/kit"), str(HERE)]
import appkeys  # noqa: E402
import fake_home  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("plugins/controllers/app", lambda home, env: fake_home.fill(home, {}))
        self.addCleanup(self.app.close)
        self.settings = self.app.home / ".config/nightdrive/settings/controllers.json"
        self.shows("Knob 1", "Study light")

    def shows(self, *texts, seconds=20):
        s = self.app.until(lambda s: all(t in s["texts"] for t in texts), seconds)
        self.assertTrue(s and all(t in s["texts"] for t in texts), (texts, s and s["texts"], self.app.output()[-1500:]))
        return s

    def saved(self):
        return json.loads(self.settings.read_text() or "{}")

    def test_a_knob_gets_a_light_by_the_keys(self):
        self.app.press("l", "l", "l", "l", "l")
        self.shows("Knob 6", "No action")
        s = self.app.press("Return", *"study")
        self.assertEqual([r["text"].split(" | ")[0] for r in s["rows"]], ["Shelf strip", "Study light"], "by room and by name")
        self.app.press("Down", "Return")
        self.shows("Knob 6: Study light", "64 %")
        self.assertEqual(self.saved(), {"launchkey-mk3.knob6": "ha.dim:light.study"})
        self.app.press("ctrl+z")
        self.shows("Knob 6: No action again")
        self.assertEqual(self.saved(), {}, "as it came, not an empty choice")
        self.app.press("Home", "d")
        self.shows("Knob 1: No action")
        self.assertEqual(self.saved(), {"launchkey-mk3.knob1": ""})
        self.app.press("Return", "Down", "Return")
        self.shows("Knob 1: System volume")
        self.assertEqual(self.saved(), {})

    def test_undo_puts_back_an_action_this_version_doesnt_know(self):
        self.settings.write_text(json.dumps({"launchkey-mk3.knob1": "volume.future"}))
        self.shows("Knob 1", "No action")
        self.app.press("Return", *"deck", "Return")
        self.shows("Knob 1: Deck's volume")
        self.app.press("ctrl+z")
        self.shows("Knob 1: No action again")
        self.assertEqual(self.saved(), {"launchkey-mk3.knob1": "volume.future"})

    def test_home_assistants_answer_keeps_the_lit_row(self):
        for typed in ("", "vol"):
            with self.subTest(typed=typed):
                command = self.app.home / ".local/bin/home-assistant"
                go, script = self.app.home / "go", command.read_text()
                go.unlink(missing_ok=True)
                name = "New lamp" + typed
                command.write_text(script.replace("#!/bin/sh\n", "#!/bin/sh\nwhile [ ! -e %s ]; do sleep 0.05; done\n" % go).replace("Floor lamp", name))
                # Not press(), which waits for the command
                self.app.ask({"keys": ["Home", *["l"] * 4, "ctrl+r", "Return", *typed, "Down", "Down"], "quiet": 60})
                lit = [r["text"] for r in self.app.ask({"keys": [], "quiet": 60})["rows"] if r["selected"]]
                self.assertEqual(len(lit), 1)
                go.touch()
                self.app.until(lambda s: not self.app.busy(), 10)
                s = self.app.press("Return")
                self.assertTrue(any(t == "Knob 5: " + lit[0].split(" | ")[0] for t in s["texts"]), (lit, s["texts"]))
                command.write_text(script)
                self.app.press("ctrl+z")

    def test_a_change_from_elsewhere_and_the_service(self):
        self.settings.write_text(json.dumps({"launchkey-mk3.knob1": "ha.dim:light.floor_lamp"}))
        self.shows("Off: nothing here works until you turn it on", "Floor lamp", "45 %")
        fake_home.told(self.app.env["XDG_RUNTIME_DIR"], levels={"knob1": 30}, touched=[1, "knob1"])
        self.shows("Free", "Mail", "30 %")
        # Something else moves the light and the knob's part of the state stays: the newer level is kept
        self.app.call("controllers", "pick", "", "pad1")
        self.shows("Pad 1", "Working", "#501 Mail: search by sender")
        fake_home.told(self.app.env["XDG_RUNTIME_DIR"], "owner")
        self.shows("Studio has it. Your actions come back when it closes.")
        (Path(self.app.env["XDG_RUNTIME_DIR"]) / "nightdrive/controllers.json").unlink()
        self.shows("Turn on")

    def test_the_xbox_controller(self):
        self.app.call("controllers", "pick", "xbox", "guide")
        self.shows("Xbox button", "xbox.guide", "Games", "Big Picture", "Launcher", "Next window", "Move", "Volume up")
        fake_home.told(self.app.env["XDG_RUNTIME_DIR"], xbox="held")
        self.shows("Free · 17 of 19 controls have an action")
        self.app.call("controllers", "pick", "xbox", "ls")
        s = self.app.press("Return")
        self.assertEqual([r["text"].split(" | ")[0] for r in s["rows"]], ["No action", "Move in lists", "Scroll"], "a stick's only")
        self.app.press("Up", "Return")
        self.shows("Left stick: No action")
        self.assertEqual(self.saved(), {"xbox.ls": ""})
        fake_home.told(self.app.env["XDG_RUNTIME_DIR"], xbox="owner")
        self.shows("A game has it. Your actions come back when it closes.")

    def test_a_wheel_that_springs_back_has_nothing_to_pick(self):
        self.app.call("controllers", "pick", "launchkey-mk3", "pitch")
        s = self.shows("Pitch wheel", "It springs back to its middle, so it can't set a level. Rules can use its signal."[:80])
        self.assertFalse(self.app.press("Return")["field"])
        self.assertNotIn("Search actions", s["texts"])

    def test_the_command_refuses_and_the_window_says_so(self):
        cli = [str(HERE.parent / "bin/controllers"), "set", "knob1", "deck.play"]
        r = subprocess.run(cli, env=self.app.env, capture_output=True, text=True)
        self.assertEqual((r.returncode, self.settings.exists() and self.saved()), (1, {}))
        self.assertIn("Knob 1 is turned", r.stderr)


if __name__ == "__main__":
    unittest.main()
