#!/usr/bin/env python3
"""Today's place over a crash, a restart and the user's close (TodayKeep.qml, #5906; kit/placeapp.py runs it), on a
made-up day: its apps' commands are stand-ins."""
import datetime
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

DAY = datetime.date.today().isoformat()


def says(*cases):
    """A command that answers with a file of the home by a word in its arguments"""
    text = "\n".join('*" %s "*) cat "$HOME/%s";;' % (word, name) for word, name in cases)
    return '#!/bin/sh\ncase " $* " in\n%s\nesac\n' % text


class Data(placeapp.Base):
    name = "today"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string { const r = store.rowData[store.index] || {}, v = list.view
                return JSON.stringify({ ready: !!store.data && !!store.data.sources && todayKeep.live, view: store.view, row: r.title || "", y: store.view === "all" ? Math.round(v.contentY) : v.indexAt(200, v.contentY + 3), list: v === null ? 0 : store.rows.count }) }
            function go(): void { """ + self.go + """ }
            function row(title: string, y: int): void { store.index = store.rowData.findIndex(r => r.title === title); Qt.callLater(() => Qt.callLater(() => list.view.contentY = y)) }
            function shut(): void { win.closed() }"""

    def tasks(self, n):
        (self.root / "home/tasks.json").write_text(json.dumps({"tasks": [
            {"number": i, "id": str(i), "title": f"Task {i}", "due": DAY, "list": "Made up"} for i in range(1, n)]}))

    def make(self):
        self.plugin("today")
        self.probe()
        home = self.root / "home"
        apps = home / "apps"
        apps.mkdir()
        self.env["TODAY_APPS_BIN"] = str(apps)
        self.env["PATH"] = f"{apps}:{self.env['PATH']}"
        empty = {"events": {"events": []}, "open": {"tasks": []}, "quick": {"rows": []}, "unread": {"total": 0, "threads": []},
                 "inbox": {"messages": []}, "signals": {"signals": []}}
        for name, value in empty.items():
            (home / f"{name}.json").write_text(json.dumps(value))
        self.tasks(60)
        for name, cases in {"calendar": [("events", "events.json")], "nightmail": [("unread", "unread.json")],
                            "tasks": [("today", "tasks.json"), ("open", "open.json"), ("quick", "quick.json")], "inbox": [],
                            "nightdrive": [("inbox", "inbox.json"), ("signals", "signals.json")]}.items():
            (apps / name).write_text(says(*cases))
            (apps / name).chmod(0o755)
        settings = home / "config/nightdrive"
        settings.mkdir(parents=True)
        (settings / "today.json").write_text(json.dumps({"suggest": False, "few": 0}))


class Tasks(Data, placeapp.Case):
    """The tasks' own list, scrolled to one in its middle"""
    go = 'store.view = "tasks"'

    def there(self, now):
        return now.get("view") == "tasks" and now["list"] > 50

    def went(self):
        super().went()
        self.ipc("row", "Task 40", "1500")
        self.assertTrue(until(lambda: self.read()["y"] > 20), self.read())
        return self.still()

    def rest(self, now):
        return (now["view"], now["row"], now["y"]) == ("tasks", "Task 1", 0)

    def test_a_row_gone_and_a_view_gone(self):
        self.went()
        self.restart()
        self.tasks(30)
        self.start()
        now = self.still()
        self.assertEqual((now["view"], now["row"]), ("tasks", "Task 1"))
        self.restart()
        d = json.loads(self.file.read_text())
        d["place"]["view"] = "suggest"          # no light day: there is no such view
        self.file.write_text(json.dumps(d))
        self.start()
        self.assertEqual(self.still()["view"], "all")

    def test_a_view_asked_for_at_the_start(self):
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: (self.ipc("openView", "mail", target="today"), self.read().get("view"))[1] == "mail"), self.log())
        self.assertTrue(until(lambda: self.read().get("ready")), self.log())
        self.assertEqual(self.still()["view"], "mail")


class Overview(Data, placeapp.Round):
    go = "store.index = store.rowData.findIndex(r => r.title === 'Task 3')"

    def there(self, now):
        return (now.get("view"), now.get("row")) == ("all", "Task 3")

    def rest(self, now):
        return (now["view"], now["row"]) == ("all", "Task 1")


if __name__ == "__main__":
    unittest.main()
