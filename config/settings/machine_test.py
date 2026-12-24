#!/usr/bin/env python3
"""Settings' rows that are more than a switch or a choice (#5872): the battery's details, a brightness by its script's
steps, the microphones' order, Claude Code's tools and accounts, and a channel asked about before it is switched. All of
it is made up (testhome.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/*
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved_test import SCRIPTS, Window, appkeys, testhome  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Machine(unittest.TestCase):
    def test_battery(self):
        w = Window(self)
        w.go("system", "battery")
        w.shows("71% · Discharging")
        self.assertIn("4 h 30 min remaining", w.picked(w.app.state()))
        s = w.app.press("Return", quiet=300)
        names = [r["text"].split(" | ")[0] for r in s["rows"]]
        self.assertEqual(names, ["Power", "Temperature", "Health", "Cycles"])
        self.assertIn("8.5 W", s["rows"][0]["text"])
        w.app.press("Return")                       # only to read
        s = w.app.press("Escape")
        self.assertIn("Battery", w.picked(s))

    def test_battery_with_a_weak_charger(self):
        # Plugged in, and it drains all the same (#5854): said on the row in place of the time left. charger.py has it
        # weak only after half a minute, so its answer is made up
        w = Window(self)
        said = {"watts": 17, "temp": None, "health": None, "cycles": None, "volts": None, "made": "",
                "charger": {"weak": True, "text": "Charger too weak: 28 W in, 45 W used"}}
        (Path(w.app.home) / ".config/topbar/scripts/sysinfo").write_text("#!/bin/sh\necho '%s'\n" % json.dumps(said))
        w.go("system", "battery")
        w.shows("Charger too weak: 28 W in, 45 W used")
        self.assertIn("71% · Discharging", w.picked(w.app.state()))

    def test_brightness_steps_past_what_changes_nothing(self):
        # the key goes on until the panel's value really changes, which a plain 5 % wouldn't here
        coarse = testhome.BRIGHTNESSCTL.replace("echo 40)", "echo 2)").replace(",100", ",8")
        w = Window(self, {"brightnessctl": coarse})
        w.go("displays", "brightness")
        w.shows("25%")
        w.app.press("Right")
        w.says("cat ~/light-screen", "3")

    def test_a_dragged_brightness_is_not_put_back(self):
        # readings that answer late, with what they read before the change
        late = testhome.BRIGHTNESSCTL.replace("echo \"made-up", "v=$(cat \"$f\" 2>/dev/null || echo 40); sleep 0.6; echo \"made-up")\
            .replace('$(cat "$f" 2>/dev/null || echo 40),40%', "$v,40%")
        w = Window(self, {"brightnessctl": late})
        w.go("displays", "brightness")
        w.shows("40%")
        w.app.press("Left")
        w.shows("35%")
        for _ in range(12):
            self.assertIn("35%", w.picked(w.app.state(200)))

    def test_no_backlight(self):
        w = Window(self, {"brightnessctl": "#!/bin/sh\nexit 1\n"})
        names = [r["text"].split(" | ")[0] for r in w.go("displays")["rows"]]
        self.assertNotIn("Screen brightness", names)
        self.assertIn("Night light", names)

    def test_microphones(self):
        w = Window(self)
        w.go("sound", "dictation-mics")
        w.app.press("Return")
        s = w.app.until(lambda s: len(s["rows"]) == 4 and "Companion" in w.picked(s))
        self.assertTrue(s, w.app.state())
        mics = SCRIPTS + "dictate-mic mics --json | jq -r '[.order[] | .kind + (if .on then \"\" else \"-\" end)] | join(\" \")'"
        w.app.press("Return")
        w.says(mics, "companion- bluetooth display usb")
        s = w.app.press("alt+Down", "alt+Down", quiet=300)      # two at once: both are written, the pick with them
        w.says(mics, "bluetooth display companion- usb")
        self.assertIn("Companion", w.picked(s))
        w.app.press("k", "k", "alt+Up")             # the first goes no further
        w.says(mics, "bluetooth display companion- usb")

    def test_accounts(self):
        w = Window(self)
        w.go("claude", "claude-accounts")
        w.shows("2 on")
        w.app.press("Return")
        s = w.app.until(lambda s: len(s["rows"]) == 2)
        self.assertIn("always on", s["rows"][0]["text"])
        w.app.press("Return", quiet=300)            # the default stays
        w.app.press("j", "Return")
        off = "~/.config/topbar/scripts/claude-accounts --all --json | jq -r '[.[] | select(.off) | .name] | join(\" \")'"
        w.says(off, "work")
        w.says("grep -c 'refreshModule claude2' ~/called", "1")
        w.app.press("Escape")
        w.shows("work off")

    def test_tools_that_dont_turn_say_why(self):
        w = Window(self)
        w.sh("touch ~/refuse")
        w.go("claude", "claude-tools")
        w.app.press("Return")
        w.shows("It was added by hand")

    def test_an_account_that_doesnt_turn_says_why(self):
        w = Window(self)
        w.go("claude", "claude-accounts")
        w.shows("2 on")
        w.sh("rm ~/.config/topbar/scripts/claude-accounts; "
             "printf '#!/bin/sh\\necho Not writable; exit 1\\n' > ~/.config/topbar/scripts/claude-accounts; chmod +x ~/.config/topbar/scripts/claude-accounts")
        w.app.press("Return", "j", "Return")
        w.shows("Not writable")

    def outlives(self, w, keys, command, want):
        """The window closes with the change under way, which is there all the same. ask: press waits for what it starts."""
        w.app.ask({"keys": keys, "quiet": 100})
        self.assertNotEqual(w.sh(command), want)
        w.app.ask({"keys": ["ctrl+q"], "quiet": 0})
        w.app.proc.wait(5)
        self.assertNotEqual(w.sh(command), want, "closed before it was written")
        end = time.monotonic() + 15
        while w.sh(command) != want and time.monotonic() < end:
            time.sleep(0.2)
        self.assertEqual(w.sh(command), want)

    def test_the_tools_outlive_the_window(self):
        w = Window(self)
        w.sh("touch ~/slow")
        w.go("claude", "claude-tools")
        self.outlives(w, ["Return"], "ls ~ | grep -x tools", "tools")

    def test_queued_changes_outlive_the_window(self):
        slow = "#!/bin/bash\ncase \"$*\" in *dictate-mic\\ move*|*dictate-mic\\ off*) sleep 1.5 ;; esac; exec %s \"$@\"\n" % sys.executable
        w = Window(self, {"python3": slow})
        w.go("sound", "dictation-mics")
        w.app.press("Return")
        self.outlives(w, ["alt+Down", "alt+Down", "alt+Down", "Return"], "jq -c '[.order, .off]' ~/.config/nightdrive/dictation.json 2>/dev/null",
                      '[["bluetooth","display","usb","companion"],["companion"]]')

    def test_the_channel_asks_first(self):
        w = Window(self)
        asked = "cat ~/.config/hypr/scripts/terminal.asked 2>/dev/null | wc -l"
        def asks(s): return any("Confirm" in p for p in s["panels"])
        w.go("system", "update-channel")
        w.shows("Stable")
        s = w.app.press("Return", "Down", "Return", quiet=400)
        self.assertIn("Switch to Development?", s["texts"])
        s = w.app.press("Escape", quiet=300)
        self.assertEqual((asks(s), w.sh(asked)), (False, "0"))
        w.app.press("Return", "Return", quiet=300)  # the one in use: nothing to ask
        self.assertEqual((asks(w.app.state()), w.sh(asked)), (False, "0"))
        w.app.press("Return", "Down", "Return", quiet=400)
        w.app.press("Return")
        w.says(asked, "1")
        self.assertIn("dev", w.sh("cat ~/.config/hypr/scripts/terminal.asked"))

    def test_a_part_that_cant_show_says_why(self):
        w = Window(self)
        w.sh("echo > ~/.cache/nightdrive/plugins")
        w.go("appearance", "bottom-bar-tasks")
        w.shows("Tasks isn’t installed")
        w.app.press("Return")
        self.assertEqual(w.sh("cat ~/.local/state/nightdrive/bottom-bar.json 2>/dev/null"), "")


if __name__ == "__main__":
    unittest.main()
