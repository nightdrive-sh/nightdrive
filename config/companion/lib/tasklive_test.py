"""The computer's part of the Tasks view (tasklive.py, #4198): a run's state only as Status.js reads it (what it asks by
its tool, never its input), the tasks' sessions alone, a branch waiting to land by the task's number, and the demo's
states on GET /api/tasks/live.

    .github/ci/check.py --test config/companion/lib/tasklive_test.py
"""
import json
import os
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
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
             mock.patch.object(tasklive, "_last", side_effect=lambda sid: ("said " + sid, "before " + sid)):
            got = tasklive.live(TASKS)
        self.assertEqual(set(got["runs"]), {"s-a"})                  # the view's tasks' sessions only
        self.assertEqual(got["runs"]["s-a"]["ask"], {"tool": "Bash", "at": 9})
        self.assertNotIn("rm -rf", json.dumps(got))                  # what it asks stays on the computer
        self.assertEqual([s["id"] for s in got["sessions"]], ["s-b"])
        self.assertEqual(got["seen"], {"a": {"last": "x", "at": 1}})
        self.assertEqual(got["last"], {"a": "said s-a"})             # open tasks with a session
        self.assertEqual(got["last_before"], {"a": "before s-a"})    # #4295: the line before it, for a closing ✅
        self.assertEqual(got["lands"], {"7": {"to_land": 2, "land_word": "Vie deviin", "land_at": 100_000, "to_try": True}})


class Served(unittest.TestCase):
    def test_the_demo_answers(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        server.Handler.state = server.State(demo=True)
        server.Handler.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.Handler.port}/api/tasks/live", timeout=10) as r:
                got = json.load(r)
        finally:
            httpd.shutdown()
        self.assertEqual(set(got), {"sessions", "runs", "seen", "last", "last_before", "lands"})
        self.assertIn("4104", got["lands"])
        self.assertTrue(any(r.get("ask") for r in got["runs"].values()))


if __name__ == "__main__":
    unittest.main()
