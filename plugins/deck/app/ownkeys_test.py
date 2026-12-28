#!/usr/bin/env python3
"""Deck's own keys (#5694), beside appkeys_test.py: a player's from the list and the sections, what a key acts on in
each, the keys in the search's field and on Claude's question, and with the key sheet up. Nothing plays: `deck ctl` only writes down
what it was asked."""
import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "config/quickshell/kit"), str(HERE)]
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

ROOT = Path(os.environ.get("APPKEYS_ROOT") or appkeys.ROOT)     # another checkout's app, as appkeys_case's
DECK = """#!/bin/sh
[ "$1" = ctl ] && { shift; echo "$*" >> "$HOME/ctl"; exit; }
case $1 in genre) echo '[]';; christmas) echo '{"tracks": [], "season": false}';; *) echo '{"albums": [], "tracks": []}';; esac
"""
# Claude waits to be allowed something, so its card's buttons have the keys
WINDOW = """#!/bin/sh
case "$*" in
    "chat can") echo '{"can": true}';;
    "chat show"*) echo '{"running": true, "thread": [], "ask": {"id": "1", "tool": "Bash", "input": {"command": "true"}}}';;
esac
"""
ASKS = {"plugins/deck/bin/deck-window": WINDOW}
PLAYER = (("space", "toggle"), ("Left", "previous"), ("Right", "next"), (",", "seek 50000"), (".", "seek 70000"), ("r", "pick shelf"))
ON_ROW = ("p", "e", "a", "f")


def fill(home, env):
    appkeys_test.Deck.fill(home, env)
    state = Path(env["XDG_RUNTIME_DIR"]) / "deck/state.json"
    d = json.loads(state.read_text())
    d["info"]["position_ms"] = 60000
    state.write_text(json.dumps(d))
    for f in home.parent.glob("tree/plugins/deck/bin/deck-window"):
        if f.resolve().is_relative_to(home.parent.resolve()):     # the stand-in, not the checkout's through a linked folder
            f.chmod(0o755)


def offered(home, env):
    """The first start's offer to set Deck up, over the window."""
    fill(home, env)
    (home / ".config/deck/window.json").unlink()


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    STAND_INS = {"test_claude_question": ASKS}
    FILLS = {"test_offer_up": offered, "test_offer_keeps_the_keys": offered, "test_offer_keeps_the_keys_narrow": offered}

    @classmethod
    def setUpClass(cls):
        # A window for each test, started a few at a time: a start is mostly waiting, and one by one they took a minute
        names = unittest.defaultTestLoader.getTestCaseNames(cls)
        with ThreadPoolExecutor(4) as pool:
            cls.apps = dict(zip(names, pool.map(cls.window, names)))

    @classmethod
    def window(cls, name):
        app = appkeys.App("plugins/deck/app", cls.FILLS.get(name, fill), {"deck": DECK}, root=ROOT, stand_ins=cls.STAND_INS.get(name))
        cls.addClassCleanup(app.close)
        app.until(lambda s: s["rows"])
        return app

    def start(self, *keys, width=0):
        self.app = self.apps[self._testMethodName]
        if width:
            self.app.resize(width)
        return self.app.press(*keys)

    def asked(self, *keys):
        """What Deck was asked by the keys."""
        log = self.app.home / "ctl"
        log.unlink(missing_ok=True)
        self.app.press(*[k.replace("space", "Space") for k in keys], quiet=250)
        return log.read_text().splitlines() if log.exists() else []

    def player(self, where):
        for key, call in PLAYER:
            asked = self.asked(key)
            if key == "." and asked == ["seek 60000"]:
                continue                    # on from where , went, unless Deck's state was read again in between
            self.assertEqual(asked, [call], "%s, %s" % (key, where))

    def test_player_from_the_list(self):
        self.start()
        self.player("the list")
        self.assertEqual(self.asked("ctrl+l"), ["like"])

    def test_player_from_the_sections(self):
        self.start("Tab")
        self.player("the sections")

    def test_player_from_narrow_sections(self):
        self.start("Tab", width=560)
        self.player("the narrow sections")

    def test_row_keys(self):
        """On a queued song: p plays it, a its album; beside the sections too, but not with the list out of sight."""
        self.start("5", "j")
        self.assertEqual(self.asked("l"), [])
        self.assertEqual(self.asked("d"), ["unqueue 0"])
        self.assertEqual(self.asked("p")[-1:], ["next"])
        self.app.press("Tab")
        self.assertEqual(self.asked("d", "Delete", "ctrl+BackSpace"), [])
        self.assertEqual(self.asked("p")[-1:], ["next"])
        self.app.press("Escape")
        self.app.resize(560)
        self.app.press("Tab")
        self.assertEqual(self.asked(*ON_ROW, "d"), [])

    def test_opened_album(self):
        """n opens what plays; p e a act on it, and ⌫, h and Esc go back from it."""
        shelf = self.start()
        for back in ("BackSpace", "h", "Escape"):
            album = self.app.press("n")
            self.assertNotEqual(album["texts"], shelf["texts"])
            self.assertEqual(self.asked("a"), ["shelf-remove spotify:album:0"])
            self.assertEqual(self.app.press(back)["rows"], shelf["rows"], back)

    def test_sections(self):
        """⏎ opens the section, l the same or the view as it was; h, ⌫ and Esc."""
        self.start("n")
        album = self.app.state()
        for keys in (("Tab", "l"), ("Tab", "Tab"), ("Tab", "h", "BackSpace"), ("Tab", "j", "Escape")):
            self.assertEqual(self.app.press(*keys)["lists"], album["lists"], keys)
        self.assertEqual(self.picked(self.app.press("Tab", "j", "l")), "Curated")
        self.assertEqual(self.picked(self.app.press("Tab", "G", "Return")), "History")
        self.assertEqual(self.picked(self.app.press("Tab", "g", "g", "Return")), "Shelf")

    @staticmethod
    def picked(s):
        return next(n["label"] for n in s["nav"] if n["selected"])

    def test_search_field(self):
        """In the field the keys are its text; Ctrl ↑ ↓ and ⌘1 leave it, Tab and ↑ do nothing."""
        s = self.start("/")
        self.assertTrue(s["field"])
        for key in ("Tab", "Up"):
            self.assertEqual(self.app.press(key), s, key)
        self.assertEqual(self.asked("p", "e", "1", "space"), [])
        self.assertEqual(self.app.state()["typed"], "pe1 ")
        self.assertTrue(self.app.press("?")["field"])
        self.assertEqual(self.picked(self.app.press("ctrl+Down")), "Queue")
        self.app.press("ctrl+f")
        self.assertEqual(self.picked(self.app.press("ctrl+1")), "Shelf")
        # From the list, ↑ and Esc go to the field
        for key in ("Up", "k", "Escape"):
            self.app.press("ctrl+f", "Down")
            self.assertFalse(self.app.state()["field"])
            self.assertTrue(self.app.press(key)["field"], key)

    def test_sheet_up(self):
        """The music's keys go on working with the sheet up, and close it."""
        self.start()
        for key, call in (("space", "toggle"), ("Right", "next")):
            self.assertTrue(self.app.press("?")["sheet"])
            self.assertEqual(self.asked(key), [call])
            self.assertFalse(self.app.state()["sheet"])

    def test_offer_up(self):
        """With a panel over the window ⌘B is still the sidebar's; the list's keys are the panel's, and Esc closes it."""
        s = self.start()
        self.assertTrue(s["panels"])
        self.assertFalse(self.app.press("ctrl+b")["nav"])
        self.assertTrue(self.app.press("ctrl+b")["nav"])
        self.assertEqual(self.asked("p", "space", "d", "ctrl+BackSpace"), [])
        self.assertFalse(self.app.press("Escape")["panels"])

    def test_offer_keeps_the_keys(self):
        """⌘1–7 change nothing behind a panel, whose the keys stay (#5712); once it is closed they work again."""
        s = self.start()
        self.assertTrue(s["panels"])
        for n in range(1, 8):
            for mod in ("ctrl", "meta"):
                key = "%s+%d" % (mod, n)
                now = self.app.press(key)
                self.assertEqual(now["focus"], s["focus"], key)
                self.assertEqual(self.picked(now), "Shelf", key)
        self.assertFalse(self.app.press("Escape")["panels"])
        self.assertEqual(self.picked(self.app.press("ctrl+2")), "Curated")

    def test_offer_keeps_the_keys_narrow(self):
        """In one pane ⌘B brings the sections, which gives the view's list the focus: not under a panel."""
        self.start(width=560)
        s = self.app.state()
        self.assertTrue(s["panels"])
        self.assertEqual(self.app.press("ctrl+b")["focus"], s["focus"])
        self.assertFalse(self.app.press("Escape")["panels"])

    def test_outputs(self):
        s = self.start()
        self.assertNotEqual(self.app.press("o")["texts"], s["texts"])
        self.assertEqual(self.app.press("Escape")["texts"], s["texts"])

    def test_claude_field(self):
        self.start("5", "j")
        s = self.app.press("ctrl+j")
        self.assertTrue(s["field"], s["focus"])

    def test_claude_question(self):
        """On its buttons no key acts on the music behind."""
        self.start("5", "j")
        self.app.until(lambda s: "Claude asks you something" in s["texts"], 5)
        s = self.app.press("ctrl+j", quiet=500)
        self.assertTrue(any("ClaudePermit" in f for f in s["focus"]), s["focus"])
        self.assertEqual(self.asked(*ON_ROW, "d", "Delete", "ctrl+BackSpace", ",", "r", "n", "1"), [])
        self.assertEqual(self.app.state()["rows"], s["rows"])
        self.assertTrue(self.app.press("?")["sheet"])
        self.assertFalse(self.app.press("x")["sheet"])


if __name__ == "__main__":
    unittest.main()
