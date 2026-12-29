#!/usr/bin/env python3
"""Settings' Apps page (#5875): the default apps, the Hyper keys, and Nightdrive's apps on and off, both ways: a key in the
window changes what the desktop's scripts then say, and what a script sets shows. The apps are made up (testapps.py). What
starts at login and the rest of the page: apps_login_test.py."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/Home.qml config/hypr/scripts/app-keys config/hypr/scripts/default-apps config/hypr/scripts/webapp-browser config/hypr/scripts/background-apps config/hypr/scripts/autostart config/hypr/scripts/firefox-prefs
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appscase  # noqa: E402
from appscase import names  # noqa: E402
from moved_test import NDS, ROOT, SCRIPTS, Window, appkeys  # noqa: E402

SHELL, TOAST = "config/settings/shell.qml", "AppToast { id: toast; c: win.look }"
KEYS = NDS + "get app-keys | jq -cS ."


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class AppsPage(appscase.Apps):
    def test_default_apps(self):
        w = Window(self)
        w.sh(SCRIPTS + "default-apps set browser alpha.desktop")
        s = self.open("default-apps", 8, w)[1]
        self.assertEqual(names(s)[0], "Browser")
        browser = SCRIPTS + "default-apps --json | jq -r '.[0].current.id'"
        w.app.press("Return", quiet=300)
        self.comes(w, lambda s: "Find more to install…" in s["texts"])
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

    def test_files_as_the_open_and_save_window(self):
        """`files picker` behind the row (#6226), played here: a change never restarts the portal, and the row says when
        it counts. Without Files (the other tests) there is no row."""
        files = """#!/bin/sh
echo "$*" >> "$HOME/picker.asked"
case "$*" in
  "picker on --no-restart") rm -f "$HOME/picker-off" ;;
  "picker off") : > "$HOME/picker-off" ;;
  *) if [ -e "$HOME/picker-off" ]; then p=off w=false; else p=on w=true; fi
     echo "{\\"picker\\": \\"$p\\", \\"files\\": true, \\"waits\\": $w, \\"failed\\": false}" ;;
esac
"""
        w = Window(self, {"files": files})
        last = len(self.open("default-apps", 9, w)[1]["rows"]) - 1
        w.app.press(*["Down"] * last)
        w.shows("From the next login")
        w.app.press("Return")
        w.shows("GTK’s window opens instead")
        w.says("grep -c '^picker off$' ~/picker.asked", "1")
        w.app.press("Return")
        w.shows("From the next login")
        w.says("grep -c '^picker on --no-restart$' ~/picker.asked", "1")

    def test_a_browser_change_that_moves_web_apps_is_no_failure(self):
        """#6190: the web apps' line was shown as why the change failed, though it went well."""
        w = Window(self, {"brave-origin": "#!/bin/sh\n", "notify-send": '#!/bin/sh\necho "$@" >> "$HOME/notified"\n'})
        apps = w.app.home / ".local/share/applications"
        brave = w.sh("command -v brave-origin")
        beta = (apps / "beta.desktop").read_text()
        (apps / "beta.desktop").write_text(beta.replace("Exec=true", "Exec=%s %%U" % brave))
        web = apps / "webapp-slack.desktop"
        web.write_text("[Desktop Entry]\nType=Application\nName=Slack\nExec=chromium-browser --app=https://slack.example "
                       "--user-data-dir=%s/.local/share/webapps/slack\n" % w.app.home)
        w.sh(SCRIPTS + "default-apps set browser alpha.desktop")
        self.open("default-apps", 8, w)
        w.app.press("Return", quiet=300)
        self.comes(w, lambda s: "Find more to install…" in s["texts"])
        w.app.press("Down", "Return")
        w.says("grep -c 'Web apps open in Beta' ~/notified", "1")
        self.assertIn("Exec=%s " % brave, web.read_text())
        s = w.app.state(1000)
        self.assertFalse([t for t in s["texts"] if "Web apps open in" in t], s["texts"])
        self.assertNotIn("critical", w.sh("cat ~/notified"))
        (apps / "alpha.desktop").unlink()                   # gone since the page read it: this change does fail
        w.app.press("Return", quiet=300)                    # the menu closed with the choice
        w.app.press("Up", "Return")
        self.comes(w, lambda s: any("No such app: alpha.desktop" in t for t in s["texts"]))

    def test_app_shortcuts(self):
        shell = (ROOT / SHELL).read_text()
        assert TOAST in shell
        # What a toast says is read once the list has changed too, on a slow machine after its 4 s: here it stays (#6018)
        w = Window(self, stand_ins={SHELL: shell.replace(TOAST, TOAST[:-1] + "; duration: 3600000 }", 1)})
        s = self.open("app-shortcuts", 1, w)[1]
        self.assertEqual(names(s)[0], "Add a shortcut…")
        w.app.press("Return")
        s = w.app.until(lambda s: "Delta" in names(s))
        self.assertIn("Delta", names(s))
        self.assertNotIn("Hush", names(s))
        w.app.press("/", "d", "e", "l", "Return", "Return", quiet=300)
        s = self.comes(w, lambda s: any(t.startswith("Hyper ") for t in s["texts"]))
        first = next(t for t in s["texts"] if t.startswith("Hyper "))[-1]
        w.app.press("Return")
        w.says(KEYS, '{"%s":"delta.desktop"}' % first)
        # It has its key: changed on that one's row
        self.comes(w, lambda s: "Delta" not in names(s) and any("opens Delta" in t for t in s["texts"]))
        w.app.press("Escape", "Escape")                     # the search, then the page
        w.app.until(lambda s: "Delta" in names(s))
        w.app.press("/", "d", "e", "l", "t", "Return", quiet=200)
        w.shows("Hyper " + first)
        w.app.press("Return", quiet=300)
        self.comes(w, lambda s: names(s)[:2] == ["App", "Key"])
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

    def test_an_app_turned_on_again_has_its_row(self):
        slow = "#!/bin/bash\n[[ $* == *pages.py* ]] && { v=$(%s \"$@\"); sleep 1; echo \"$v\"; exit; }\nexec %s \"$@\"\n" % (sys.executable, sys.executable)
        w = Window(self, {"python3": slow})
        w.go("apps")
        plugins = "~/.cache/nightdrive/plugins"
        w.sh("cp %s ~/all; grep -v contacts ~/all > %s" % (plugins, plugins))
        w.app.ask({"keys": [], "quiet": 400})
        w.sh("cat ~/all > " + plugins)                      # while the pages are being read without it
        w.app.state(2500)
        self.comes(w, lambda s: "Contacts" in names(s))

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


if __name__ == "__main__":
    unittest.main()
