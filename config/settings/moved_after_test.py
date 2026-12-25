#!/usr/bin/env python3
"""The pages that have moved to Settings (#5722), from their review: the pick as pictures come and go, and a change that a slow read
doesn't undo"""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/SoundState.qml config/hypr/scripts/wallpaper config/hypr/scripts/brightness config/hypr/scripts/low-power config/hypr/scripts/game-mode config/quickshell/BatteryInfo.js config/quickshell/AskClaudePrefs.qml config/hypr/scripts/claude-write
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved_test import SCRIPTS, Window, appkeys, appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class After(unittest.TestCase):
    def test_an_added_picture_shows(self):
        w = Window(self)
        w.go("appearance", "background")
        w.app.press("Return")
        w.app.until(lambda s: len(s["rows"]) == 4)
        w.app.press("g", "g", "Return")
        s = w.app.until(lambda s: len(s["rows"]) == 5 and w.picked(s) == "new", 10)
        self.assertEqual((len(s["rows"]), w.picked(s)), (5, "new"))

    def test_the_pick_stays_as_a_picture_goes(self):
        w = Window(self)
        w.go("appearance", "background")
        w.app.press("Return")
        w.app.until(lambda s: len(s["rows"]) == 4)
        w.app.press("g", "g", "l")
        s = w.app.press("d", "Return", quiet=1500)
        self.assertNotIn(w.picked(s), ("Add…", "mine"))
        self.assertEqual(appkeys_case.row_pick(s), 1)

    def test_a_read_under_way_does_not_undo_a_change(self):
        # sounds answers late, with what it read before the change
        slow = "#!/bin/bash\nv=$(%s \"$@\"); r=$?; case \"$*\" in *\"get notifications\"*) sleep 1 ;; esac; echo \"$v\"; exit $r\n" % sys.executable
        w = Window(self, {"python3": slow})
        w.go("region")
        w.app.call("settings", "openAt", "behaviour", "system-sounds")
        w.app.ask({"keys": ["Return"], "quiet": 60})
        w.app.state(2500)
        w.app.press("Return")                       # it shows off, so this turns it on
        w.says(SCRIPTS + "sounds system", "on")

    def test_a_slider_waits_for_its_value(self):
        slow = "#!/bin/bash\ncase \"$*\" in *\"get bar\"*) sleep 2 ;; esac; exec %s \"$@\"\n" % sys.executable
        w = Window(self, {"python3": slow})
        w.app.call("settings", "openAt", "appearance", "top-bar-opacity")
        w.app.ask({"keys": ["Right"], "quiet": 60})
        w.shows("100%")
        w.app.state(500)
        self.assertEqual(w.sh(SCRIPTS + "bar-style opacity"), "100")


if __name__ == "__main__":
    unittest.main()
