#!/usr/bin/env python3
"""Settings' rows that are written, removed or open further (#5873): the computer's name, remote login and Claude writes, and,
on a made-up page, the kinds no page has yet: a password, a page in a page, a command in a terminal. The computer's name, its
sshd and its windows are made up (testhome.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/pages/*.json config/quickshell/prefs/* config/hypr/scripts/claude-write
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from moved_test import SCRIPTS, Window, appkeys, testhome  # noqa: E402

ON = SCRIPTS + "claude-write instructions | jq -r '.on | join(\"|\")'"
BLOCKED = "jq -r '.blocked | join(\"|\")' ~/.local/state/nightdrive/claude-write.json"
# System's rows as the kinds: a password, and networks that open further, each forgotten on its own page or from the list
KINDS = """import QtQuick
import Quickshell
SettingsPage {
    id: page
    property var networks: ["Home: 5 GHz", "Cafe"]
    property var said: []
    function say(what) { Quickshell.execDetached(["bash", "-c", 'printf "%s\\\\n" "$1" >> ~/said', "_", what]) }
    function forget(n) { return { question: "Forget " + n + "?", action: "Forget", run: () => { page.networks = page.networks.filter(x => x !== n); page.say("forgot " + n) } } }
    controls: ({
        "computer-name": { kind: "page", text: "", rows: networks.map(n => ({ id: n, kind: "page", name: n, glyph: "wifi", section: "Known", remove: forget(n), rows: [
            { id: "auto", name: "Join by itself", glyph: "wifi", on: true, set: on => page.say(n + " " + on) },
            { id: "password", kind: "text", secret: true, name: "Password", glyph: "lock", save: t => page.say("[" + t + "]"), check: t => t.length < 4 ? "Too short" : "" },
            { id: "more", kind: "page", name: "More", glyph: "wifi", rows: [{ id: "all", kind: "action", name: "Forget here", glyph: "trash-2", run: () => forget(n).run() }] },
            { id: "forget", kind: "action", name: "Forget", glyph: "trash-2", ask: forget(n), run: () => forget(n).run() }] })) },
        "remote-login": { kind: "action", run: () => { Quickshell.clipboardText = "two words\\n"; page.say("copied") } },
        "update-channel": { kind: "terminal", run: ["echo", "two words"] },
        "printers": { kind: "terminal", run: ["echo", "asked"], ask: { question: "Run it?", action: "Run", glyph: "play" } }
    })
}
"""


def names(s):
    return [r["text"].split(" | ")[0] for r in s["rows"]]


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Rows(unittest.TestCase):
    def type(self, w, text):
        return w.app.press(*({" ": "Space", "#": "#"}.get(c, "shift+" + c.lower() if c.isupper() else c) for c in text))

    def test_the_computers_name(self):
        w = Window(self)
        w.go("system", "computer-name")
        w.shows("Test computer")
        s = w.app.press("Return", quiet=300)
        self.assertTrue(s["panels"], s)
        self.type(w, "nope")
        s = w.app.press("Escape", quiet=300)
        self.assertEqual((s["panels"], w.sh("cat ~/hostnamectl.asked 2>/dev/null")), ([], ""))
        w.app.press("Return", "Return", quiet=300)          # the same name: nothing to ask a password for
        self.assertEqual(w.sh("cat ~/hostnamectl.asked 2>/dev/null"), "")
        w.app.press("Return", quiet=300)
        self.type(w, "my mac")                              # the old one is picked, so this replaces it
        w.app.press("Return")
        w.says("cat ~/hostnamectl.asked", "set-hostname --pretty my mac")
        w.shows("my mac")
        w.sh("touch ~/refuse")
        w.app.press("Return", quiet=300)
        self.type(w, "other")
        w.app.press("Return")
        w.shows("Access denied")
        w.shows("my mac")

    def test_remote_login(self):
        w = Window(self)
        w.go("system", "remote-login")
        w.shows("Off")
        s = w.app.press("Return", quiet=300)
        self.assertEqual(names(s), ["Remote login"])
        w.app.press("Return")
        w.says("cat ~/sshd", "on")
        s = w.app.until(lambda s: len(s["rows"]) == 2)
        self.assertIn("Allow from “Home Wi-Fi”", names(s))
        w.app.press("j", "Return")
        w.says("cat ~/trusted", "yes")
        w.app.press("Return")
        w.says("cat ~/trusted", "no")
        w.sh("echo Not authorized > ~/refuse")              # its password prompt cancelled: as it was, and nothing said
        s = w.app.press("k", "Return", quiet=1500)
        self.assertIn("with SSH", w.picked(s))
        w.sh("echo The password prompt timed out > ~/refuse")
        w.app.press("Return")
        w.shows("timed out")
        self.assertEqual(w.sh("cat ~/sshd"), "on")
        w.app.press("Escape")
        w.shows("On")

    def test_instructions(self):
        w = Window(self)
        w.go("claude", "claude-writes-instructions")
        w.shows("None")
        s = w.app.press("Return", quiet=300)
        self.assertEqual((names(s)[0], names(s)[-1]), ("Add an instruction…", "Open in text editor"))
        w.app.press("Return", quiet=300)
        self.type(w, "#no")
        s = w.app.press("Return", quiet=300)
        self.assertTrue(s["panels"])                        # it stays, to be put right
        self.assertTrue(any("can’t start with #" in t for t in s["texts"]), s["texts"])
        w.app.press("ctrl+a")
        self.type(w, "be: brief")
        w.app.press("Return")
        w.says(ON, "be: brief")
        w.shows("Add an instruction")                       # another at once
        w.app.press("j", "Return")                          # an example on
        w.says(ON + " | tr '|' '\\n' | wc -l", "2")
        s = w.app.press("g", "g")                           # in the file's order: the example first
        self.assertNotIn("brief", w.picked(s))
        s = w.app.press("j", "d", quiet=300)
        self.assertIn("Remove this instruction?", s["texts"])
        w.app.press("Escape", quiet=300)
        self.assertIn("be: brief", w.sh(ON))
        w.app.press("d", quiet=300)
        s = w.app.press("Return", quiet=500)
        w.says(ON + " | grep -c brief", "0")
        self.assertNotIn("be: brief", names(w.app.state()))
        w.app.press("shift+g", "Return")
        w.says("grep -c write.txt ~/opened", "1")
        w.app.press("Escape")
        w.shows("1 in use")

    def test_left_out_apps(self):
        w = Window(self)
        w.go("claude", "claude-writes-apps")
        w.shows("None")
        s = w.app.press("Return", quiet=300)
        self.assertEqual(names(s), ["Add an open app…"])
        s = w.app.press("Return", quiet=300)
        self.assertIn("Slack", s["texts"])
        self.assertNotIn("org.keepassxc.keepassxc", s["texts"])     # always left out
        w.app.press("Return")
        w.says(BLOCKED, "slack")
        w.app.press("Return", "Return")                     # the keys are back on the list, though its rows changed
        w.says(BLOCKED, "slack|org.gnome.gedit")
        w.shows("No other app is open")
        w.app.press("g", "g", "Return", quiet=300)          # ⏎ asks as d does
        w.app.press("Return")
        w.says(BLOCKED, "org.gnome.gedit")
        w.app.press("Escape")
        w.shows("1 app")

    def test_a_change_that_fails_says_why(self):
        w = Window(self)
        w.go("claude", "claude-writes-terminals")
        w.sh("mkdir -p ~/.local/state/nightdrive; echo '{broken' > ~/.local/state/nightdrive/claude-write.json")
        w.app.press("Return")
        w.shows("error")

    def test_kinds(self):
        w = Window(self, stand_ins={"config/settings/SystemPage.qml": KINDS})
        said, asked = "cat ~/said 2>/dev/null", "cat ~/.config/hypr/scripts/terminal.asked 2>/dev/null"
        w.go("system", "update-channel")
        w.shows("In a terminal")
        w.app.press("Return")
        w.says(asked, "--class floating-tui --wait -- echo two words")
        w.go("system", "printers")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Run it?", s["texts"])
        self.assertNotIn("asked", w.sh(asked))
        w.app.press("Return")
        w.says(asked + " | grep -c asked", "1")

        w.go("system", "computer-name")
        self.assertEqual(names(w.app.press("Return", quiet=300)), ["Home: 5 GHz", "Cafe"])
        s = w.app.press("Return", quiet=300)                # a page in the page
        self.assertEqual(names(s), ["Join by itself", "Password", "More", "Forget"])
        w.app.press("Return")
        w.says(said, "Home: 5 GHz false")
        w.app.press("j", "Return", quiet=300)
        self.type(w, "abc")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Too short", s["texts"])
        s = w.app.press("d", "Return", quiet=300)
        self.assertFalse(any("abc" in t for t in s["texts"]), "the password is kept")
        w.says(said + " | tail -1", "[abcd]")
        s = w.app.press("Escape", quiet=300)
        self.assertIn("Home: 5 GHz", w.picked(s))
        w.app.press("j", "Return", "shift+g", "Return", quiet=300)
        s = w.app.press("Return", quiet=500)                # forgotten on its own page, which closes
        w.says(said + " | tail -1", "forgot Cafe")
        self.assertEqual(names(w.app.state()), ["Home: 5 GHz"])
        s = w.app.press("Return", "j", "j", "Return", quiet=300)
        self.assertEqual(names(s), ["Forget here"])
        s = w.app.press("Return", quiet=500)                # two pages gone at once: back past both
        self.assertEqual(names(s), [])
        s = w.app.press("Escape", quiet=300)
        self.assertIn("Computer name", w.picked(s))

    def test_a_pasted_line_break(self):
        w = Window(self, stand_ins={"config/settings/SystemPage.qml": KINDS})
        w.go("system", "remote-login")
        w.app.press("Return")
        w.says("cat ~/said", "copied")
        w.go("system", "computer-name")
        w.app.press("Return", "Return", "j", "Return", "ctrl+v", quiet=300)
        w.app.press("Return")
        w.says("tail -n +2 ~/said", "[two words]")          # the copied line's end isn't the password's
        w.app.press("Return", "ctrl+v", "ctrl+v", quiet=300)
        s = w.app.press("Return", quiet=300)
        self.assertIn("It has a line break in it", s["texts"])
        self.assertEqual(w.sh("wc -l < ~/said"), "2")


if __name__ == "__main__":
    unittest.main()
