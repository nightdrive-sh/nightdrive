#!/usr/bin/env python3
"""The pages that have moved to Settings (#5722) change the same settings as the launcher's levels, both ways: a key in
the window changes what the desktop's scripts then say, and what a script sets shows on the page. The levels and the
pages read and write through the same parts (config/quickshell/prefs), which this runs too."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/SoundState.qml config/hypr/scripts/wallpaper config/hypr/scripts/brightness config/hypr/scripts/low-power config/hypr/scripts/game-mode config/quickshell/BatteryInfo.js config/quickshell/AskClaudePrefs.qml config/hypr/scripts/claude-write
import json
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/settings")]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import testhome  # noqa: E402
sys.path.insert(0, str(ROOT / "config/settings/lib"))
import pages  # noqa: E402

SCRIPTS = "~/.config/hypr/scripts/"
NDS = "python3 -I ~/.config/hypr/scripts/ndsettings.py "

# page, row, the keys that change it (⏎ opens a choice's menu, on the one in use), what then says so, and the answer; then what
# sets it from elsewhere, and the row's text after. A switch's text says nothing: its next ⏎ does
CHOICES = [
    ("appearance", "color", ["Down", "Return", "Escape"], SCRIPTS + "theme color", "blue", SCRIPTS + "theme color amber", "Amber"),
    ("appearance", "top-bar-opacity", ["Left", "Left"], SCRIPTS + "bar-style opacity", "90", SCRIPTS + "bar-style opacity 40", "40%"),
    ("appearance", "top-bar-icons", ["Down", "Return"], SCRIPTS + "bar-style icons", "dark", SCRIPTS + "bar-style icons light", "White"),
    ("appearance", "top-bar-icon-opacity", ["Right"], SCRIPTS + "bar-style icon-opacity", "90", SCRIPTS + "bar-style icon-opacity 55", "55%"),
    ("appearance", "top-bar-highlight", ["Down", "Return"], SCRIPTS + "bar-style highlight", "white", SCRIPTS + "bar-style highlight black", "Black"),
    ("appearance", "top-bar-date", ["Down", "Return"], "~/.config/topbar/scripts/clock style", "dmy", "~/.config/topbar/scripts/clock style iso", "ISO"),
    ("appearance", "screensaver-style", ["Down", "Return"], SCRIPTS + "idle style", "saver", SCRIPTS + "idle style rain", "Rain"),
    ("appearance", "screensaver-after", ["Down", "Return"], SCRIPTS + "idle saver", "15", SCRIPTS + "idle saver 0", "Never"),
    ("appearance", "screen-off", ["Down", "Return"], SCRIPTS + "idle off", "45", SCRIPTS + "idle off 0", "Locks after 30 min"),
    ("behaviour", "notification-time", ["Down", "Return"], NDS + "get notifications seconds", "7", NDS + "set notifications seconds=20", "20 s"),
    ("behaviour", "notification-volume", ["Down", "Return", "Escape"], SCRIPTS + "sounds level", "80", SCRIPTS + "sounds level 40", "40%"),
    ("behaviour", "regular-sound", ["Down", "Return", "Escape"], SCRIPTS + "sounds regular", "drop", SCRIPTS + "sounds regular none", "None"),
    ("behaviour", "urgent-sound", ["Down", "Return", "Escape"], SCRIPTS + "sounds urgent", "plip-fall", SCRIPTS + "sounds urgent pulse", "Pulse"),
    ("behaviour", "scroll-speed", ["Down", "Return", "Escape"], "cat ~/.local/state/nightdrive/mouse-scroll", "1.5",
     "echo 3 > ~/.local/state/nightdrive/mouse-scroll", "3×"),
    ("displays", "brightness", ["Left"], "cat ~/light-screen", "35", "echo 80 > ~/light-screen", "80%"),
    ("displays", "keyboard-backlight", ["Right"], "cat ~/light-kbd", "50", "echo 20 > ~/light-kbd", "20%"),
    ("sound", "dictation-media", ["Down", "Return"], SCRIPTS + "dictate-media --json | jq -r .mode", "lower", SCRIPTS + "dictate-media set keep", "Keep playing"),
    ("system", "game-mode", ["Down", "Down", "Return"], "cat ~/profile", "performance", SCRIPTS + "game-mode off", "Off"),
    ("claude", "claude-writes-model", ["Down", "Return"], "jq -r .model " + "~/.local/state/nightdrive/claude-write.json", "opus",
     SCRIPTS + "claude-write set model haiku", "Haiku"),
    ("sound", "volume", ["Right"], "wpctl get-volume @DEFAULT_AUDIO_SINK@", "Volume: 0.45", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.80", "80%"),
    ("sound", "microphone", ["Left"], "wpctl get-volume @DEFAULT_AUDIO_SOURCE@", "Volume: 0.35", "wpctl set-volume @DEFAULT_AUDIO_SOURCE@ 0.60", "60%"),
]
# page, row, what says so, on's and off's answers, what turns it off
LAUNCHER = "python3 -c 'import json, os; print(json.load(open(os.path.expanduser(\"~/.local/state/nightdrive/launcher.json\")))[\"%s\"])'"
STATE = "~/.local/state/nightdrive/"
SWITCHES = [
    ("appearance", "bottom-bar-sound", SCRIPTS + "sounds sessions", "on", "off", True),
    ("appearance", "bottom-bar-sessions", "grep -c sessions " + STATE + "bottom-bar.json", "0", "1", True),
    ("appearance", "bottom-bar-tasks", "grep -c quick " + STATE + "bottom-bar.json", "0", "1", True),
    ("appearance", "bottom-bar-ask", "grep -c ask " + STATE + "bottom-bar.json", "0", "1", True),
    ("appearance", "bottom-bar", "cat " + STATE + "claude-sessions-bar", "on", "off", True),
    ("displays", "night-light", SCRIPTS + "nightlight status", "on", "off", False),
    ("system", "low-power-mode", SCRIPTS + "low-power status", "on", "off", False),
    ("system", "low-power-suggest", SCRIPTS + "low-power suggest", "on", "off", True),
    ("claude", "claude-tools", "ls ~/tools 2>/dev/null | wc -l", "1", "0", False),
    ("claude", "claude-writes-terminals", "jq -r .terminals " + STATE + "claude-write.json", "true", "false", False),
    ("claude", "crash-reports", SCRIPTS + "crash-report status", "on", "off", False),
    ("claude", "ask-claude-recent", "grep -c recent " + STATE + "ask-claude.json", "0", "1", True),
    ("claude", "ask-claude-name", "grep -c label " + STATE + "ask-claude.json", "0", "1", True),
    ("behaviour", "internet-alerts", SCRIPTS + "net-watch status", "on", "off", True),
    ("behaviour", "system-sounds", SCRIPTS + "sounds system", "on", "off", True),
    ("behaviour", "volume-key-sound", SCRIPTS + "sounds volume", "on", "off", True),
    *[("behaviour", row, LAUNCHER % key, "True", "False", on) for row, key, on in (
        ("fuzzy-search", "fuzzy", True), ("shortcut-hints", "shortcuts", True), ("decimal-comma", "comma", False),
        ("launcher-music", "deck", False), ("launcher-contacts", "contacts", True), ("launcher-notes", "notes", True))],
]


class Window:
    """A window of its own, with what the desk's scripts say in its home."""
    def __init__(self, case, stubs=None, stand_ins=None):
        self.case = case
        self.app = appkeys.App("config/settings", fill=testhome.fill, stubs={**testhome.STUBS, **(stubs or {})},
                               stand_ins={**testhome.STAND_INS, **(stand_ins or {})})
        case.addCleanup(self.app.close)
        self.app.until(lambda s: s["rows"])

    def sh(self, command):
        r = subprocess.run(["bash", "-c", command], env=self.app.env, cwd=self.app.home, capture_output=True, text=True, timeout=30)
        return r.stdout.strip()

    def go(self, page, row=""):
        self.app.call("settings", "openAt", page, row)
        return self.app.state(150)

    def picked(self, s):
        at = appkeys_case.row_pick(s)
        return s["rows"][at]["text"] if at >= 0 else ""

    def says(self, command, want):
        """What command says once it says want (a change is written by a program of its own)."""
        self.app.until(lambda _: self.sh(command) == want, 8)
        self.case.assertEqual(self.sh(command), want)

    def shows(self, text):
        s = self.app.until(lambda s: text in self.picked(s), 8)
        self.case.assertIn(text, self.picked(s or self.app.state()))


PARTS = 5       # windows side by side: a change and its reading mostly wait


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Moved(unittest.TestCase):
    def shared(self, items, check):
        """check(window, item) for each, in PARTS windows at once; what failed is told by its row."""
        def part(mine):
            w, wrong = Window(self), []
            for item in mine:
                try:
                    check(w, item)
                except AssertionError as e:
                    wrong.append("%s: %s" % (item[1], e))
            return wrong
        with ThreadPoolExecutor(PARTS) as pool:
            self.assertEqual([x for wrong in pool.map(part, [items[i::PARTS] for i in range(PARTS)]) for x in wrong], [])

    def test_choices_and_sliders(self):
        def both_ways(w, choice):
            page, row, keys, getter, want, setter, text = choice
            w.go(page, row)
            w.app.press(*([] if keys[0] in ("Left", "Right") else ["Return"]), *keys, quiet=400)
            w.says(getter, want)
            w.go("region")                      # away, and back: the page reads anew
            w.sh(setter)
            w.go(page, row)
            w.shows(text)
        self.shared(CHOICES, both_ways)

    def test_switches(self):
        def turn(w, switch):
            page, row, getter, on, off, was = switch
            w.go(page, row)
            w.app.press("Return")
            w.says(getter, off if was else on)
            w.app.press("Return")
            w.says(getter, on if was else off)
        self.shared(SWITCHES, turn)

    def test_sound(self):
        w = Window(self)
        w.go("sound", "volume")
        w.app.press("Return")
        w.shows("Muted")
        w.go("sound", "sound-output")
        w.app.press("j", "Return")
        w.says("cat ~/default", "42")
        w.go("sound", "sound-input")
        w.app.press("j", "Return")
        w.says("cat ~/default", "52")

    def test_region(self):
        w = Window(self)
        self.assertIn("Finland", w.go("region")["rows"][0]["text"])
        w.app.press("j", "Return")
        w.says(SCRIPTS + "region", "se")

    def test_the_launchers_file_is_followed(self):
        w = Window(self)
        # The launcher saves its settings: the window has them at once, and turns that value
        path = w.app.home / ".local/state/nightdrive/launcher.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        w.go("region")
        path.write_text('{"fuzzy": false}\n')
        w.go("behaviour", "fuzzy-search")
        w.app.press("Return", quiet=200)
        w.says(LAUNCHER % "fuzzy", "True")

    def test_top_bar_items(self):
        w = Window(self)
        hidden, order = NDS + "get bar hidden", NDS + "get bar order"
        w.go("appearance", "top-bar-items")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Top bar items", s["texts"])
        names = [r["text"] for r in s["rows"]]
        self.assertGreater(len(names), 5)
        s = w.app.press("j", "Return", quiet=300)
        self.assertEqual(len(re.findall(r'"', w.sh(hidden))), 2)
        s = w.app.press("alt+Down", quiet=300)       # one place on, the pick with it
        self.assertEqual(w.picked(s), names[1])
        self.assertEqual([r["text"] for r in s["rows"]][:3], [names[0], names[2], names[1]])
        self.assertIn(",", w.sh(order))
        s = w.app.press("Escape")
        self.assertIn("Items", w.picked(s))

    def test_background(self):
        w = Window(self)
        current = SCRIPTS + "wallpaper current"
        w.go("appearance", "background")
        w.app.press("Return")
        s = w.app.until(lambda s: len(s["rows"]) == 4 and "nightdrive" in w.picked(s))
        self.assertTrue(s, w.app.state())
        w.app.press("h", "Return", quiet=300)
        self.assertTrue(w.sh(current).endswith("dunes.jpg"))
        s = w.app.press("d")                         # a bundled one can't go
        self.assertEqual(s["panels"], [])
        w.app.press("h")
        self.assertIn("mine", w.picked(w.app.state()))
        s = w.app.press("d")
        self.assertIn("Move mine to the trash?", s["texts"])
        s = w.app.press("Escape")
        self.assertEqual((s["panels"], len(s["rows"])), ([], 4))


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class After(unittest.TestCase):
    """What the review of #5722 found."""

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


class Data(unittest.TestCase):
    def test_every_row_is_someones(self):
        """A row opens elsewhere (level, run) or its page's file says what it does: one or the other, not neither."""
        for page in ("appearance", "behaviour", "sound", "region", "displays", "claude", "system", "network", "bluetooth", "apps", "backup"):
            qml = (ROOT / "config/settings" / (page.capitalize() + "Page.qml")).read_text()
            mine = set(re.findall(r'^\s+"([a-z-]+)": ', qml, re.M))
            raw = json.loads((pages.PAGES / (page + ".json")).read_text())
            rows = [r for s in raw["sections"] for r in s["rows"]]
            self.assertEqual(mine, {r["id"] for r in rows if "level" not in r and "run" not in r}, page)


if __name__ == "__main__":
    unittest.main()
