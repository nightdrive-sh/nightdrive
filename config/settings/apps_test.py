#!/usr/bin/env python3
"""Settings' Apps page (#5875): the default apps, the Hyper keys, what starts at login or stays in the background,
Nightdrive's apps on and off, and Firefox's and Home Assistant's settings, both ways: a key in the window changes what the
desktop's scripts then say, and what a script sets shows. A long page finds its apps by what is typed. The apps are made
up (testapps.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/Home.qml config/hypr/scripts/app-keys config/hypr/scripts/default-apps config/hypr/scripts/background-apps config/hypr/scripts/autostart config/hypr/scripts/firefox-prefs
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved_test import NDS, SCRIPTS, Window, appkeys  # noqa: E402

LOGIN = "tr '\\n' ' ' < ~/.local/state/nightdrive/autostart"
KEYS = NDS + "get app-keys | jq -cS ."
HIDDEN = "jq -c .hidden ~/.local/state/nightdrive/home.json"


def names(s):
    return [r["text"].split(" | ")[0] for r in s["rows"]]


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Apps(unittest.TestCase):
    def open(self, row, count, w=None):
        w = w or Window(self)
        w.go("apps", row)
        w.app.press("Return")
        s = w.app.until(lambda s: len(s["rows"]) >= count)
        self.assertGreaterEqual(len(s["rows"]), count, s)
        return w, s

    def test_default_apps(self):
        w = Window(self)
        w.sh(SCRIPTS + "default-apps set browser alpha.desktop")
        s = self.open("default-apps", 8, w)[1]
        self.assertEqual(names(s)[0], "Browser")
        browser = SCRIPTS + "default-apps --json | jq -r '.[0].current.id'"
        s = w.app.press("Return", quiet=300)
        self.assertIn("Find more to install…", s["texts"])
        w.app.press("Down", "Return")
        w.says(browser, "beta.desktop")
        w.shows("Beta")
        w.app.press("Escape")
        w.sh(SCRIPTS + "default-apps set browser alpha.desktop")
        w.go("region")
        self.open("default-apps", 8, w)
        w.shows("Alpha")
        w.app.press("j", "Return", "Return", quiet=300)     # Email has none here: only more to find
        w.says("cat ~/called | grep -c 'openLevel swsearch'", "1")
        w.says("cat ~/called | grep -c 'setQuery email'", "1")

    def test_app_shortcuts(self):
        w, s = self.open("app-shortcuts", 1)
        self.assertEqual(names(s)[0], "Add a shortcut…")
        w.app.press("Return")
        s = w.app.until(lambda s: "Delta" in names(s))
        self.assertIn("Delta", names(s))
        self.assertNotIn("Hush", names(s))
        w.app.press("/", "d", "e", "l", "Return", "Return", quiet=300)
        s = w.app.state(200)
        first = next(t for t in s["texts"] if t.startswith("Hyper "))[-1]
        w.app.press("Return")
        w.says(KEYS, '{"%s":"delta.desktop"}' % first)
        s = w.app.until(lambda s: "Delta" not in names(s))
        self.assertNotIn("Delta", names(s))                 # it has its key: changed on that one's row
        self.assertTrue(any("opens Delta" in t for t in s["texts"]), s["texts"])
        w.app.press("Escape", "Escape")                     # the search, then the page
        w.app.until(lambda s: "Delta" in names(s))
        w.app.press("/", "d", "e", "l", "t", "Return", quiet=200)
        w.shows("Hyper " + first)
        s = w.app.press("Return", quiet=300)
        self.assertEqual(names(s)[:2], ["App", "Key"])
        w.app.press("Return", "a", "l", "p", "Return")      # another app, by its name
        w.says(KEYS, '{"%s":"alpha.desktop"}' % first)
        w.shows("Alpha")
        w.app.press("j", "Return", "Down", "Return")        # another key: this one is free, and its page closes
        w.app.until(lambda s: names(s)[:1] == ["Add a shortcut…"])
        moved = w.sh(NDS + "get app-keys | jq -r 'to_entries[] | select(.value == \"alpha.desktop\") | .key'")
        self.assertNotIn(moved, ("", first))
        w.sh(SCRIPTS + "app-keys set %s beta.desktop" % moved)      # changed elsewhere
        w.go("region")
        s = self.open("app-shortcuts", 2, w)[1]
        self.assertIn("Beta", names(w.app.until(lambda s: "Beta" in names(s))))
        w.app.press("/", "b", "e", "t", "a", "Return", "Return", quiet=300)
        w.app.press("shift+g", "Return")                    # no app
        w.app.until(lambda s: names(s)[:1] == ["Add a shortcut…"])
        self.assertNotIn("beta.desktop", w.sh(KEYS))

    def test_startup(self):
        w, s = self.open("startup", 4)
        self.assertEqual(names(s), ["Delta", "Alpha", "Beta", "Gamma"])     # those on first; not a hidden or a missing one
        w.app.press("Return")
        w.says(LOGIN, "")
        self.assertEqual(names(w.app.state()), names(s))    # turned, it stays where it was
        w.app.press("j", "Return", "Return", "Return")
        w.says(LOGIN, "alpha.desktop")
        w.app.press("Escape")
        w.shows("1 app")
        w.sh(SCRIPTS + "autostart toggle beta.desktop")
        w.go("region")
        s = self.open("startup", 4, w)[1]
        self.assertEqual(names(s)[:2], ["Alpha", "Beta"])

    def test_the_search_is_the_pages(self):
        w, s = self.open("startup", 4)
        self.assertEqual(names(w.app.press("/", "s", "u", "r", "f")), ["Alpha"])     # by its words
        s = w.app.press("ctrl+a", "h", "u", "s", "h")
        self.assertEqual(names(s), ["Hush"])                # a hidden one only here
        w.app.press("Return", "Return")
        w.says(LOGIN, "delta.desktop hush.desktop")
        s = w.app.press("Escape", quiet=300)                # the search first, then the page
        self.assertIn("Hush", names(s))
        self.assertIn("Startup", s["texts"])
        s = w.app.press("/", "z", "z", quiet=300)
        self.assertEqual((names(s), "Nothing matches" in s["texts"]), ([], True))
        s = w.app.press("Escape", "Escape", quiet=300)
        self.assertIn("Startup", w.picked(s))
        s = w.app.press("/", "w", "a", "l", "l", "p", "a", "p", "e", "r", quiet=300)
        self.assertIn("Background", names(s))               # on the page itself it is over all settings

    def test_background(self):
        w = Window(self)
        w.sh("echo 'Alpha = ^something-else$' > ~/.config/hypr/background-apps.local")
        self.open("background-apps", 4, w)
        s = w.app.press("/", "g", "a", "m", "Return", "Return")
        listed = SCRIPTS + "background-apps | grep Gamma"
        w.says(listed, r"Gamma = ^(gamma\.win|org\.example\.Gamma|Gamma)$")
        w.app.press("Escape", quiet=200)
        w.app.press("Escape")
        w.shows("1 app")                                    # the line named Alpha is another app's
        w.sh(SCRIPTS + "background-apps set Gamma off; " + SCRIPTS + "background-apps set Removed on '^removed$'")
        w.go("region")
        s = self.open("background-apps", 5, w)[1]
        self.assertEqual(names(s)[0], "Removed")
        self.assertIn("Not installed", s["rows"][0]["text"])
        w.app.press("Return")
        w.says(SCRIPTS + "background-apps | grep -c Removed", "0")

    def test_a_hidden_app_in_the_background(self):
        w = Window(self)
        w.sh("echo 'Hush = ^hush[.]win$' > ~/.config/hypr/background-apps.local")
        s = self.open("background-apps", 5, w)[1]
        self.assertEqual(names(s)[0], "Hush")               # it is on, though hidden: known by its window's class
        w.app.press("Return", "Return")
        w.says(SCRIPTS + "background-apps | grep Hush", "Hush = ^hush[.]win$")

    def test_an_app_turned_on_again_has_its_row(self):
        slow = "#!/bin/bash\n[[ $* == *pages.py* ]] && { v=$(%s \"$@\"); sleep 1; echo \"$v\"; exit; }\nexec %s \"$@\"\n" % (sys.executable, sys.executable)
        w = Window(self, {"python3": slow})
        w.go("apps")
        plugins = "~/.cache/nightdrive/plugins"
        w.sh("cp %s ~/all; grep -v contacts ~/all > %s" % (plugins, plugins))
        w.app.ask({"keys": [], "quiet": 400})
        w.sh("cat ~/all > " + plugins)                      # while the pages are being read without it
        w.app.state(2500)
        self.assertIn("Contacts", names(w.app.state()))

    def test_nightdrive_apps(self):
        w, s = self.open("nightdrive-apps", 2)
        self.assertEqual(names(s), ["Deck", "Mail"])
        w.app.press("Return")
        w.says("ls ~ | grep ^off", "off-deck")
        w.app.press("Escape")
        w.shows("1 off")
        w.app.press("Return", "Return")
        w.says("ls ~ | grep -c ^off", "0")
        w.sh("touch ~/refuse")
        w.app.press("Return")
        s = w.app.until(lambda s: any("No room" in t for t in s["texts"]))
        self.assertTrue(any("No room on the disk" in t for t in s["texts"]), s["texts"])
        w.app.press("Escape")
        self.assertNotIn("off", w.picked(w.app.state(300)))         # it is still on

    def test_firefox(self):
        w, s = self.open("firefox", 4)
        status = SCRIPTS + "firefox-prefs status"
        w.app.press("Return", "j", "Return", "j", "Return")
        w.says(status, "links=tab tabbar=always startup=restore")
        w.sh(SCRIPTS + "firefox-prefs startup empty")
        w.go("region")
        self.open("firefox", 4, w)
        w.app.press("j", "j", "Return")                     # it shows on, so this turns it off
        w.says(status, "links=tab tabbar=always startup=restore")

    def test_home_assistant(self):
        w = Window(self)
        w.go("apps", "home-assistant")
        self.assertEqual(w.sh("cat ~/ha.asked 2>/dev/null"), "")    # asked only on its own page
        s = self.open("home-assistant", 12, w)[1]
        w.shows("Lights | 3")
        w.app.press("Return")
        w.says(HIDDEN, '["automation","button","input_button","light"]')
        w.app.press("shift+g", "Return")
        w.says(HIDDEN, '["automation","light"]')
        self.assertEqual(names(s)[-1], "Buttons")
        w.sh("echo '{\"hidden\": []}' > ~/.local/state/nightdrive/home.json")
        w.app.state(500)
        w.app.press("g", "g", "Return")
        w.says(HIDDEN, '["light"]')


if __name__ == "__main__":
    unittest.main()
