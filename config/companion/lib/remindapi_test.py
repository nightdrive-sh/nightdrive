"""A reminder's Done and Later from the phone (remindapi.py, #4498): Done runs the real `remind done` on an open reminder
in a throwaway home, then answers 404 as it is gone; Later passes its choice; bad ids, choices and requests are refused
before remind runs; a failing remind is a 500 and leaves the banner; the demo takes any.

    .github/ci/check.py --test config/companion/lib/remindapi_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import remindapi  # noqa: E402


class Fake:
    """A stand-in remind: what it was asked, and the answer it gives"""

    def __init__(self, code=0, out='{"id": "r1", "message": "Bins out", "at": "2026-12-07T10:15"}', err=""):
        self.calls, self.answer = [], (code, out, err)

    def __call__(self, args):
        self.calls.append(args)
        return self.answer


class RealDoneTest(unittest.TestCase):
    """The real remind script, its state in a throwaway home"""

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"HOME": self.home, "NIGHTDRIVE_SIGNALS": "/bin/true"})
        self.env.start()
        state = os.path.join(self.home, ".local/state/nightdrive")
        os.makedirs(state)
        row = {"id": "r1", "message": "Bins out", "note": "", "came": int(time.time()), "closed": None,
               "returns": ["1h", "login"], "back": None}
        with open(os.path.join(state, "reminders-open.json"), "w") as f:
            json.dump({"reminders": [row]}, f)
        self.state = state

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.home)

    def test_done_then_gone(self):
        dismissed = []
        api = remindapi.Remind(dismiss=dismissed.append)
        code, answer = api.post(["r1", "done"], None)
        self.assertEqual((code, answer["ok"], answer["reminder"]["message"]), (200, True, "Bins out"))
        self.assertEqual(dismissed, ["r1"])     # its banner leaves the desktop too
        with open(os.path.join(self.state, "reminders-open.json")) as f:
            self.assertEqual(json.load(f)["reminders"], [])
        with open(os.path.join(self.state, "reminders-done.json")) as f:
            self.assertEqual([r["id"] for r in json.load(f)["reminders"]], ["r1"])
        # a second press (the watch's after the phone's): it is done already
        code, answer = api.post(["r1", "done"], None)
        self.assertEqual(code, 404)
        self.assertIn("No open reminder", answer["error"])
        self.assertEqual(dismissed, ["r1"])


class RequestTest(unittest.TestCase):
    def test_later_passes_its_choice(self):
        run, dismissed = Fake(), []
        code, answer = remindapi.Remind(run, dismissed.append).post(["r1", "later"], {"choice": "tomorrow"})
        self.assertEqual(code, 200)
        self.assertEqual(run.calls, [["later", "r1", "tomorrow", "--json"]])
        self.assertEqual(answer["reminder"], {"id": "r1", "message": "Bins out", "at": "2026-12-07T10:15"})
        self.assertEqual(dismissed, ["r1"])

    def test_refused_before_remind_runs(self):
        run = Fake()
        api = remindapi.Remind(run, lambda rid: None)
        for parts, body, code in ((["r1", "later"], {"choice": "5"}, 400), (["r1", "later"], None, 400),
                                  (["r 1", "done"], None, 400), (["..", "done"], None, 400),
                                  (["r1\n", "done"], None, 400),
                                  (["r1", "cancel"], None, 404), (["r1"], None, 404), (["r1", "done", "x"], None, 404)):
            self.assertEqual(api.post(parts, body)[0], code, (parts, body))
        self.assertEqual(run.calls, [])

    def test_a_failing_remind_keeps_the_banner(self):
        dismissed = []
        api = remindapi.Remind(Fake(1, "", "The timer didn't start: no bus\n"), dismissed.append)
        self.assertEqual(api.post(["r1", "later"], {"choice": "15"}),
                         (500, {"error": "The timer didn't start: no bus"}))
        self.assertEqual(dismissed, [])

    def test_demo_takes_any(self):
        with mock.patch("builtins.print"):
            code, answer = remindapi.Demo().post(["made-up", "later"], {"choice": "60"})
        self.assertEqual((code, answer["reminder"]["id"]), (200, "made-up"))


if __name__ == "__main__":
    unittest.main()
