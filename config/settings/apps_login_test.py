#!/usr/bin/env python3
"""Settings' Apps page (#5875), beside apps_test.py: what starts at login or stays in the background, and Firefox's and Home
Assistant's settings, both ways. A long page finds its apps by what is typed. The apps are made up (testapps.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/Home.qml config/hypr/scripts/app-keys config/hypr/scripts/default-apps config/hypr/scripts/background-apps config/hypr/scripts/autostart config/hypr/scripts/firefox-prefs
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appscase  # noqa: E402
from appscase import names  # noqa: E402
from moved_test import SCRIPTS, Window, appkeys  # noqa: E402

LOGIN = "tr '\\n' ' ' < ~/.local/state/nightdrive/autostart"
HIDDEN = "jq -c .hidden ~/.local/state/nightdrive/home.json"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Login(appscase.Apps):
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
        w.app.press("/", "s", "u", "r", "f")
        self.comes(w, lambda s: names(s) == ["Alpha"])      # by its words
        w.app.press("ctrl+a", "h", "u", "s", "h")
        self.comes(w, lambda s: names(s) == ["Hush"])       # a hidden one only here
        w.app.press("Return", "Return")
        w.says(LOGIN, "delta.desktop hush.desktop")
        w.app.press("Escape", quiet=300)                    # the search first, then the page
        self.comes(w, lambda s: "Hush" in names(s) and len(s["rows"]) > 1 and "Startup" in s["texts"])
        w.app.press("/", "z", "z", quiet=300)
        self.comes(w, lambda s: names(s) == [] and "Nothing matches" in s["texts"])
        w.app.press("Escape", "Escape", quiet=300)
        self.comes(w, lambda s: "Startup" in w.picked(s))
        w.app.press("/", "w", "a", "l", "l", "p", "a", "p", "e", "r", quiet=300)
        self.comes(w, lambda s: "Background" in names(s))   # on the page itself it is over all settings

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
