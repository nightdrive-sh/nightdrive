#!/usr/bin/env python3
"""Chat's own keys, and the shared ones from the places appkeys_test.py doesn't go to (#5701): the message field, the
searches, Other networks, one pane on a conversation, a form over it, and with the key sheet up. In its demo (Fake.js)."""
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

WAITS = {"plugins/chat/backend/chatd.py": "import sys\nsys.stdin.read()\n"}

# Not the demo: a server of one's own among the networks, and what Chat asks is written down
OWN = """import json, os, sys
net = {"name": "Mine", "address": "shown", "about": "", "own": True}
print(json.dumps({"event": "hello", "networks": {"mine": net}, "suggested": [], "nick": "aurora"}), flush=True)
for line in sys.stdin:
    with open(os.path.expanduser("~/asked"), "a") as f:
        f.write(line)
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A window for each test, started a few at a time: a start is mostly waiting
        names = unittest.defaultTestLoader.getTestCaseNames(cls)
        with ThreadPoolExecutor(4) as pool:
            cls.apps = dict(zip(names, pool.map(cls.window, names)))

    @classmethod
    def window(cls, name):
        own = name == "test_own_server"
        app = appkeys.App("plugins/chat/app", stand_ins={"plugins/chat/backend/chatd.py": OWN} if own else WAITS,
                          stays=("chatd.py",))
        cls.addClassCleanup(app.close)
        app.until(lambda s: s["focus"])
        if not own and name != "test_first_start":
            app.call("chat", "demo", "aurora")
            app.until(lambda s: s["nav"])
        return app

    def setUp(self):
        self.app = self.apps[self._testMethodName]
        self.press = self.app.press

    def on(self, s=None):
        return next((i for i, n in enumerate((s or self.app.state())["nav"]) if n["selected"]), -1)

    def side(self, s):
        return any(n["active"] for n in s["nav"])

    def picked(self, s=None):
        return next((i for i, r in enumerate((s or self.app.state())["rows"]) if r["selected"]), -1)

    def test_letters_in_the_field(self):
        s = self.press("Tab", "d", "n", "w", "/", "?", "1", "G")
        self.assertEqual((s["typed"], s["sheet"], self.on(s)), ("dnw/?1G", False, 0))
        s = self.press("Escape")
        self.assertTrue(self.side(s))
        self.assertEqual(self.press("Return")["typed"], "dnw/?1G")          # the draft stays
        self.assertEqual(self.on(self.press("ctrl+Down")), 1)
        self.assertEqual(self.press("ctrl+Up")["typed"], "dnw/?1G")

    def test_sidebar(self):
        n = len(self.app.state()["nav"])
        self.assertEqual(self.on(self.press("9")), min(9, n) - 1)
        self.assertEqual(self.on(self.press("G")), n - 1)
        self.assertEqual(self.on(self.press("g", "g")), 0)
        shown = self.app.state()["texts"]
        self.assertNotEqual(self.press("w")["texts"], shown)
        self.press("w")
        self.assertEqual(len(self.press("ctrl+d")["nav"]), n)               # ⌘ and a letter isn't the letter's
        for key in ("d", "Delete", "ctrl+BackSpace", "meta+BackSpace"):
            self.assertEqual(len(self.press(key)["nav"]), n - 1, key)
            self.assertEqual(len(self.press("ctrl+z")["nav"]), n, key)
        self.press("Tab")
        self.assertEqual(len(self.press("ctrl+z", "ctrl+BackSpace")["nav"]), n)

    def test_find(self):
        for key in ("/", "n", "ctrl+n", "meta+n"):
            s = self.press(key)
            self.assertIn("Find a channel", s["texts"], key)
            self.assertTrue(s["field"], key)
            s = self.press("Escape")
            self.assertNotIn("Find a channel", s["texts"], key)
            self.press("Escape")
        self.press("/")
        first = self.picked()
        self.assertEqual(self.picked(self.press("Down", "Down")), first + 2)
        self.assertEqual(self.picked(self.press("Up")), first + 1)
        self.assertGreater(self.picked(self.press("Next")), first + 2)
        self.assertEqual(self.picked(self.press("Prior")), first + 1)
        s = self.press("Tab")                       # to the sidebar, the search staying open; back with Tab
        self.assertTrue(self.side(s) or not s["field"])
        self.assertIn("Find a channel", s["texts"])
        self.assertTrue(self.press("Tab")["field"])
        s = self.press("Tab", "k")                  # the row picked already comes back from the search
        self.assertEqual(self.on(s), 0)
        self.assertNotIn("Find a channel", s["texts"])

    def test_ctrl_down_from_a_search(self):
        """The next row, and the keys in its field: not in the search's, out of sight."""
        s = self.press("/", "ctrl+Down")
        self.assertEqual((self.on(s), s["field"]), (1, True))
        self.assertEqual(self.press("x")["typed"], "x")

    def test_ctrl_down_with_no_rows(self):
        """Nothing to go to: the search keeps its field and what is typed."""
        for _ in self.app.state()["nav"]:
            self.press("d")
        s = self.press("/", "a", "ctrl+Down", "ctrl+Up", "b")
        self.assertEqual((s["nav"], s["field"], s["typed"]), ([], True, "ab"))

    def test_message_search(self):
        s = self.press("ctrl+f")
        self.assertTrue(s["field"] and any(t.startswith("Search ") for t in s["texts"]))
        s = self.press("Escape")
        self.assertTrue(s["field"])
        self.assertEqual(self.on(s), 0)

    def test_other_networks(self):
        self.app.call("chat", "networks", "")
        s = self.app.until(lambda s: "Other networks" in s["texts"])
        self.assertFalse(s["field"])
        n = len(s["nav"])
        at = self.picked(s)
        self.assertEqual(self.picked(self.press("j", "Down")), at + 2)
        self.assertEqual(self.picked(self.press("k", "Up")), at)
        s = self.press("d", "Delete", "w", "ctrl+BackSpace")                # no server of one's own, nor the channel behind
        self.assertEqual((len(s["nav"]), self.picked(s)), (n, at))
        self.assertTrue(self.press("Return")["field"])
        self.assertFalse(self.press("Escape")["field"])
        self.assertTrue(self.press("h")["field"])
        self.assertNotIn("Other networks", self.press("Escape")["texts"])

    def test_own_server(self):
        """d removes the picked server of one's own, without a question: so ⌘⌫ doesn't."""
        self.app.call("chat", "networks", "")
        self.app.until(lambda s: "Mine" in str(s["rows"]))
        asked = self.app.home / "asked"
        self.press("ctrl+BackSpace", "meta+BackSpace", quiet=300)
        self.assertNotIn("mine", asked.read_text())
        self.press("d", quiet=300)
        self.assertIn("mine", asked.read_text())

    def test_one_pane(self):
        """The conversation alone, and who is here: the rows out of sight stay as they are."""
        self.app.resize(560)
        n = len(self.app.state()["nav"])
        s = self.press("Return")
        self.assertEqual((s["nav"], s["field"]), ([], True))
        self.assertEqual(len(self.press("Escape")["nav"]), n)
        s = self.press("w")
        self.assertEqual((s["nav"], s["field"]), ([], False))
        self.assertEqual(self.press("d", "j", "2", "ctrl+BackSpace")["texts"], s["texts"])
        self.assertTrue(self.press("w")["field"])
        self.press("Escape", "w")
        self.assertTrue(self.press("h")["field"])
        s = self.press("Escape")
        self.assertEqual((len(s["nav"]), self.on(s)), (n, 0))

    def test_form(self):
        """The topic's field: Tab and Ctrl ↓ don't lead out of it, Esc lets it be and goes to the message field."""
        rows = [n["label"] for n in self.app.state()["nav"]]
        for i in range(len(rows)):                  # the channel the user runs, whose topic they may set
            self.app.call("chat", "topic")
            s = self.app.state(200)
            if s["field"]:
                break
            self.press("j")
        self.assertTrue(s["field"])
        at, topic = self.on(s), s["typed"]
        s = self.press("Tab", "ctrl+Down")
        self.assertEqual((self.on(s), s["typed"]), (at, topic))
        s = self.press("Escape")
        self.assertEqual((s["field"], s["typed"]), (True, ""))

    def test_sheet(self):
        n = len(self.app.state()["nav"])
        self.assertTrue(self.press("?")["sheet"])
        s = self.press("d")                         # it closes the sheet, and leaves no channel under it
        self.assertEqual((s["sheet"], len(s["nav"])), (False, n))
        self.assertTrue(self.press("Tab", "ctrl+?")["sheet"])
        s = self.press("x")
        self.assertEqual((s["sheet"], s["field"], s["typed"]), (False, True, ""))

    def test_first_start(self):
        """Before a name is given no key of the window works but ⌘Q."""
        s = self.app.state()
        self.assertEqual(self.press("ctrl+f", "ctrl+n")["texts"], s["texts"])
        self.assertFalse(self.press("ctrl+q"))


if __name__ == "__main__":
    unittest.main()
