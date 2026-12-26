"""GET /api/today (todayview.py, #6026): the desktop's review cut to what the page shows, kept a moment and asked for anew
after a change, one run for two devices, the plugin off, and a command that fails. The command is a stand-in; mail's
subjects are in nothing the Hub gets.

    .github/ci/check.py --test config/companion/lib/todayview_test.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import todayview  # noqa: E402

TASK = {"id": "t1", "number": 1, "title": "Pay the invoice", "due": "2026-12-05", "due_label": "5.12.", "overdue": True, "list": "Home",
        "priority": "high", "kind": "bug"}
REVIEW = {
    "date": "2026-12-07", "now": "2026-12-07T09:00", "sources": ["mail", "tasks"], "errors": {"mail": "no answer in 8 s"},
    "events": [{"title": "Secret meeting"}], "tasks": [TASK], "needs": [TASK | {"state": "waiting", "why": "Which?"}],
    "quick": [{"id": "q", "kind": "step", "title": "Update", "source": "#7 Ship it", "icon": "zap", "cmd": "rm secret"}],
    "mail": {"total": 12, "threads": [{"id": "thread:1", "message": "<id@x>", "date": "2026-12-07", "authors": "Anna", "subject": "Hi", "tags": ["unread"]}]},
    "inbox": {"unread": 1, "messages": [{"id": "m1", "title": "Build done", "at": "2026-12-07T06:00", "from": "#9", "dir": "/secret"}]},
    "sessions": [{"id": "s1", "name": "Fix", "window": "0x1", "status": "asking", "task": 7, "cwd": "/secret"}],
    "settings": {"suggest": True, "few": 3},
    "suggestions": {"state": "ready", "suggestions": [{"task": 4, "title": "Write the docs", "why": "Short", "list": "Work"}]}}


class TodayView(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.plugins = self.dir / "plugins"
        self.plugins.write_text("calendar\ntoday\n")
        self.say(json.dumps(REVIEW))
        self.view = todayview.Computer(self.plugins, self.dir / "today")

    def say(self, words, code=0):
        """The stand-in: prints words, and a line in `runs` for each run"""
        (self.dir / "out").write_text(words)
        cmd = self.dir / "today"
        cmd.write_text(f'#!/bin/sh\necho "$*" >> "{self.dir}/runs"\nsleep 0.2\ncat "{self.dir}/out"\nexit {code}\n')
        cmd.chmod(0o755)

    def runs(self):
        return (self.dir / "runs").read_text().splitlines() if (self.dir / "runs").exists() else []

    def get(self, **query):
        return todayview.get(self.view, [], {k: [v] for k, v in query.items()})

    def test_cut_to_the_rows(self):
        code, got = self.get()
        self.assertEqual((code, self.runs()), (200, ["show --json"]))
        self.assertEqual(got["tasks"], [{"id": "t1", "number": 1, "title": "Pay the invoice", "due": "2026-12-05", "overdue": True, "list": "Home"}])
        self.assertEqual((got["needs"][0]["state"], got["needs"][0]["why"]), ("waiting", "Which?"))
        self.assertEqual(got["mail"], {"total": 12, "threads": [{"date": "2026-12-07", "authors": "Anna", "subject": "Hi"}]})
        self.assertEqual(got["suggestions"], [{"task": 4, "title": "Write the docs", "why": "Short"}])
        self.assertEqual((got["errors"], got["installed"], got["date"]), ({"mail": "no answer in 8 s"}, True, "2026-12-07"))
        self.assertNotRegex(json.dumps(got).lower(), "secret|thread:|id@x")

    def test_suggestions_only_while_they_are_on(self):
        self.assertEqual(todayview.cut(REVIEW | {"settings": {"suggest": False}})["suggestions"], [])

    def test_a_review_with_parts_missing(self):
        got = todayview.cut({"date": "2026-12-07", "mail": None, "tasks": None, "suggestions": None})
        self.assertEqual((got["tasks"], got["mail"], got["suggestions"]), ([], {"total": 0, "threads": []}, []))

    def test_kept_and_fresh(self):
        self.get()
        self.get()
        self.assertEqual(len(self.runs()), 1)
        self.get(fresh="1")
        self.assertEqual(len(self.runs()), 2)

    def test_two_devices_at_once_share_one_run(self):
        both = [threading.Thread(target=self.get) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(len(self.runs()), 1)

    def test_without_the_plugin(self):
        self.plugins.write_text("calendar\n")
        self.assertEqual(self.get(), (200, {"installed": False}))
        self.plugins.unlink()
        self.assertEqual(self.get(), (200, {"installed": False}))
        self.assertEqual(self.runs(), [])

    def test_a_failure_is_told_and_not_kept(self):
        self.say("khal: no calendars", code=1)
        code, got = self.get()
        self.assertEqual((code, "no calendars" in got["error"]), (500, True))
        self.say("[]")
        self.assertEqual(self.get()[0], 500)
        self.say(json.dumps(REVIEW))
        self.assertEqual(self.get()[0], 200)

    def test_only_this_answer_has_the_mail(self):
        """What the Hub gets is written by these: none of them reads the review"""
        for name in ("snapshot.py", "calendarcopy.py", "push.py"):
            self.assertNotIn("todayview", (HERE / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
