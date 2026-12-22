#!/usr/bin/env python3
"""The shared keys in Today's window (kit/appkeys_case.py, #5667), on a made-up day: its apps' commands are stand-ins."""
import datetime
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

DAY = datetime.date.today().isoformat()
EVENTS = {"events": [{"uid": str(i), "calendar": "c", "calendar_name": "Made up", "title": "Event %d" % i, "start": DAY,
                      "end": DAY, "all_day": True} for i in range(3)]}
TASKS = {"tasks": [{"number": i, "id": str(i), "title": "Task %d" % i, "due": DAY, "list": "Made up"} for i in range(1, 6)]}
NEEDS = {"tasks": [{"number": i, "id": str(i), "title": "Wait %d" % i, "waiting": "Which?", "list": "Made up"} for i in (8, 9)]}


def says(*cases):
    """A command that answers by a word in its arguments, and notes each other call: what a row was opened with."""
    text = "\n".join("*' %s '*) echo '%s';;" % (word, json.dumps(out)) for word, out in cases)
    return "#!/bin/sh\ncase \" $* \" in\n%s\n*) echo \"$*\" >> ~/opened;;\nesac\n" % text


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Today(appkeys_case.Case):
    APP, FOLDER = "today", "plugins/today/app"
    PLACES = {"overview": ["j"], "list": ["3", "j"], "sidebar": ["Tab", "j"], "narrow list": ["3", "j"], "narrow sidebar": ["Tab", "j"]}
    STUBS = {"calendar": says(("events", EVENTS)), "nightmail": says(("unread", {"total": 0, "threads": []})),
             "tasks": says(("today", TASKS), ("open", NEEDS), ("quick", {"rows": []})),
             "inbox": says(), "nightdrive": says(("inbox", {"messages": []}), ("signals", {"signals": []}))}
    # A row opens in its app, which the window doesn't show: test_opens
    STILL = {(p, t): "opens its app" for p in ("overview", "list", "narrow list") for t in ("l", "o", "⏎")}

    @classmethod
    def fill(cls, home, env):
        folder = home / ".config/nightdrive"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "today.json").write_text(json.dumps({"suggest": False, "few": 0}))

    def rows(self, s):
        """The ones that are picked, in the window's order: headings and "No unread mail" are rows of the kit too, and a
        list's rows are made in an order of their own"""
        return {**s, "rows": sorted((r for r in s["rows"] if r["text"].startswith(("Event ", "Task ", "Wait "))), key=lambda r: r["text"])}

    def ready(self, s):
        return len(s["nav"]) > 2 and bool(self.rows(s)["rows"])

    def pick(self, s):
        return super().pick(self.rows(s))

    def count(self, s):
        return super().count(self.rows(s))

    def test_opens(self):
        for place, keys in (("overview", ("o", "Return")), ("list", ("l", "o", "Return", "Right"))):
            app, _ = self.go(place)
            for n, key in enumerate(keys, 1):
                app.press(key, quiet=300)
                note = app.home / "opened"
                self.assertEqual(note.read_text().splitlines() if note.exists() else [],
                                 [{"overview": "open-event c 1 " + DAY, "list": "task 2"}[place]] * n, "%s in the %s" % (key, place))
            app.close()

    def test_view_not_in_the_sidebar(self):
        app = self.fresh()
        app.call("today", "openView", "suggest")
        self.assertEqual(self.nav(app.state(200)), -1)
        self.assertEqual(self.nav(app.press("1")), 0)

    def test_suggestions_off(self):
        """r stays in the view it was pressed in, and says why nothing came (#5687)"""
        app, before = self.go("list")
        after = app.press("r", quiet=300)
        self.assertEqual((self.nav(after), self.count(after)), (self.nav(before), self.count(before)))
        self.assertTrue(any("suggestions are off" in t for t in after["texts"]), after["texts"])

    def test_suggestions_asked_for(self):
        """On, r goes to a view the sidebar has, on a day that isn't light and with nothing suggested too (#5687). Claude
        isn't asked: the only open tasks here already need the user"""
        app, before = self.go("list")
        (app.home / ".config/nightdrive/today.json").write_text(json.dumps({"suggest": True, "few": 0}))
        app.call("today", "reload")
        app.state(300)
        after = app.press("r", quiet=300)
        self.assertGreater(self.nav(after), self.nav(before))
        self.assertEqual(len(after["nav"]), len(before["nav"]) + 1)

    def test_done_from_the_sidebar(self):
        app, _ = self.go("sidebar")
        self.assertTrue(any("marks a task done" in t for t in app.press("Home", "ctrl+d")["texts"]))


if __name__ == "__main__":
    appkeys_case.main()
