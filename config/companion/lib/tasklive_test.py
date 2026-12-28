"""The computer's part of the Tasks view (tasklive.py, #4198): a run's state only as Status.js reads it (what it asks by
its tool, never its input), the tasks' sessions alone, a branch waiting to land by the task's number, and the demo's
states on GET /api/tasks/live; the quick tasks without what opens them, and their ✓ (#4493).

    .github/ci/check.py --test config/companion/lib/tasklive_test.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import tasklive  # noqa: E402

TASKS = [{"uid": "a", "number": 7, "list": "home", "done": False, "session": "s-a"},
         {"uid": "b", "number": 8, "list": "home", "done": True, "session": "s-b"},
         {"uid": "c", "number": 9, "list": "home", "done": False, "session": ""}]


class Live(unittest.TestCase):
    def test_runs_seen_and_lands_of_the_view_tasks(self):
        runs = {"s-a": {"running": True, "queued": 1, "status": "", "message": "", "at": 0, "started": 5,
                        "ask": {"id": "q", "tool": "Bash", "input": {"command": "rm -rf ~/secret"}, "at": 9},
                        "background": []},
                "s-other": {"running": True}}
        with mock.patch.object(tasklive.runs, "every", return_value=runs), \
             mock.patch.object(tasklive.seen, "every", return_value={"a": {"last": "x", "at": 1}, "zz": {}}), \
             mock.patch.object(tasklive.worktree, "waiting", return_value={7: [(2, "dev", 100, "/w-7")], 8: [(1, "dev", 1, "/w-8")]}), \
             mock.patch.object(tasklive.store, "lists", return_value=[]), \
             mock.patch.object(tasklive.landing, "tryable", return_value=True), \
             mock.patch.object(tasklive, "_sessions", return_value=[{"id": "s-b", "status": "busy"}, {"id": "s-x"}]), \
             mock.patch.object(tasklive, "_quick", return_value=[]), \
             mock.patch.object(tasklive, "_last", side_effect=lambda sid: ("said " + sid, "before " + sid)):
            got = tasklive.live(TASKS)
        self.assertEqual(set(got["runs"]), {"s-a"})                  # the view's tasks' sessions only
        self.assertEqual(got["runs"]["s-a"]["ask"], {"tool": "Bash", "at": 9})
        self.assertNotIn("rm -rf", json.dumps(got))                  # what it asks stays on the computer
        self.assertEqual([s["id"] for s in got["sessions"]], ["s-b"])
        self.assertEqual(got["seen"], {"a": {"last": "x", "at": 1}})
        self.assertEqual(got["last"], {"a": "said s-a"})             # open tasks with a session
        self.assertEqual(got["last_before"], {"a": "before s-a"})    # #4295: the line before it, for a closing ✅
        self.assertEqual(got["lands"], {"7": {"to_land": 2, "land_word": "Land in dev", "land_at": 100_000, "to_try": True}})

    def test_quick_tasks_without_what_opens_them(self):
        rows = [{"id": "u1", "kind": "later", "title": "Anna: the offer", "body": "Can you\nlook at it",
                 "app": {"name": "Mail", "entry": "nightmail"}, "open": ["nightmail", "show", "x"],
                 "clear": {"topic": "mail.sent"}, "icon": "mail"},
                {"id": "step:u2:s1", "kind": "step", "title": "Restart", "cmd": "nightdrive restart",
                 "task": {"number": 12, "title": "Ship it", "uid": "u2"}, "until": "2026-12-08T18:00"}]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "quick.json"
            f.write_text(json.dumps({"rows": rows}))
            with mock.patch.object(tasklive.quick, "CACHE", f):
                got = tasklive._quick()
            with mock.patch.object(tasklive.quick, "CACHE", Path(d) / "none.json"):
                self.assertEqual(tasklive._quick(), [])
        self.assertEqual(got[0], {"id": "u1", "kind": "later", "title": "Anna: the offer", "body": "Can you",
                                  "app": "Mail", "task": None, "until": "", "icon": "mail"})
        self.assertEqual(got[1]["icon"], "")        # one from before the icons (#4518)
        self.assertEqual((got[1]["task"], got[1]["until"]), ({"number": 12, "title": "Ship it"}, "2026-12-08T18:00"))
        self.assertNotIn("nightdrive restart", json.dumps(got))     # a command and an argv are the desktop's

    def test_a_quick_id_is_checked(self):
        with self.assertRaises(ValueError):
            tasklive.Live(None).quick_done("x; rm -rf ~")


class Served(unittest.TestCase):
    def test_the_demo_answers(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        server.Handler.state = server.State(demo=True)
        server.Handler.port = httpd.server_address[1]
        base = f"http://127.0.0.1:{server.Handler.port}/api/tasks"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(base + "/live", timeout=10) as r:
                got = json.load(r)
            # A quick task's ✓: gone on the next look
            req = urllib.request.Request(base + "/quick/demo-q1/done", data=b"", method="POST",
                                         headers={"X-Companion": "1"})
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertTrue(json.load(r)["done"])
            with urllib.request.urlopen(base + "/live", timeout=10) as r:
                after = json.load(r)
        finally:
            httpd.shutdown()
        self.assertEqual(set(got), {"sessions", "runs", "seen", "last", "last_before", "lands", "quick"})
        self.assertIn("demo-q1", [q["id"] for q in got["quick"]])
        self.assertNotIn("demo-q1", [q["id"] for q in after["quick"]])
        self.assertIn("4104", got["lands"])
        self.assertTrue(any(r.get("ask") for r in got["runs"].values()))

    def test_a_change_from_the_page_is_read_at_once(self):
        """Land's next look has it landed, also when a look begun before it ends after it (#6199)"""
        files = mock.Mock(**{"read.return_value": {"tasks": []}})
        view, said = tasklive.Live(files), iter(["waiting", "old", "landed", "later"])
        with mock.patch.object(tasklive, "live", side_effect=lambda tasks: next(said)):
            self.assertEqual([view.read(), view.read()], ["waiting", "waiting"])      # kept for a moment
            view.forget()

            def crossed(tasks):
                view.forget()
                return next(said)
            with mock.patch.object(tasklive, "live", side_effect=crossed):
                view.read()
            self.assertEqual([view.read(), view.read()], ["landed", "landed"])


if __name__ == "__main__":
    unittest.main()
