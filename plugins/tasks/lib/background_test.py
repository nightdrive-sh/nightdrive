#!/usr/bin/env python3
"""A command a turn leaves in the background (#4009, turn.py): run with `.github/ci/check.py --test
plugins/tasks/lib/background_test.py`. Claude Code (work_test.py's fake, with FAKE_BACKGROUND) gives its result and
keeps running for a command started with run_in_background, as a local server. The turn ends at the result: the
session shows as not running, with what it runs in the background, and a message written then goes to Claude at
once, not to a queue that waited until the command ended. Its end starts a turn of Claude's own; Stop ends it."""

import json
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


class Background(unittest.TestCase):
    setUp_, tearDown_, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def setUp(self):
        self.setUp_()
        self.sid = ""

    def tearDown(self):
        # A held Claude outlives the test otherwise
        if self.sid and self.tasks("runs", "--json").get(self.sid, {}).get("background"):
            self.tasks("stop", "1")
        self.tearDown_()

    def held(self):
        return self.until(lambda: (r := self.tasks("runs", "--json").get(self.sid)) and r["background"]
                          and not r["running"] and r)

    def test_a_message_goes_while_the_command_runs(self):
        self.project()
        log = self.fakes()
        self.env["FAKE_BACKGROUND"] = "4"
        self.sid = self.tasks("start", "--json", "1")["session"]
        began = time.monotonic()
        r = self.held()
        self.assertEqual((r["status"], [(w["text"], w["agent"]) for w in r["background"]], r["queued"], r["waits"]),
                         ("done", [("Serve", False)], 0, True))
        # Written now: a turn of its own at once, in the same Claude (the command still runs), not "queued"
        self.assertFalse(self.tasks("say", "--json", "1", "Is it stuck?")["queued"])
        second = self.calls(log, 2)[1]
        self.assertEqual(second["argv"][-1], "Is it stuck?")
        self.ended(self.sid, 2)
        self.assertLess(time.monotonic() - began, 3.5, "the message waited for the background command")
        self.assertEqual([w["text"] for w in self.tasks("runs", "--json")[self.sid]["background"]], ["Serve"])
        # The command ends: Claude's own turn says so, and then it lets go
        self.until(lambda: not (r := self.tasks("runs", "--json")[self.sid])["background"] and not r["running"]
                   and sum(1 for e in self.events(self.sid) if e.get("type") == "nightdrive_end") == 3)
        turns = [e for e in self.events(self.sid) if e.get("type") == "nightdrive_turn"]
        self.assertEqual([(t["prompt"][:12], t.get("by", "")) for t in turns],
                         [("Do task #1: ", ""), ("Is it stuck?", ""), ("", "background")])
        self.assertEqual(len(self.calls(log, 2)), 2, "a second Claude was started")
        self.assertFalse(self.tasks("runs", "--json")[self.sid]["waits"])
        self.assertFalse((Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{self.sid}.works").exists())

    def test_the_bar_has_it_at_work_until_the_agent_ends(self):
        """No "your turn" in the sessions bar, nor its signal, while Claude waits for its own agent (#6345)"""
        self.project()
        self.fakes()
        self.env.update(FAKE_BACKGROUND="60", FAKE_BACKGROUND_TYPE="local_agent")
        self.sid = self.tasks("start", "--json", "1")["session"]
        r = self.held()
        self.assertEqual((r["background"][0]["agent"], r["waits"], r["waitedOut"]), (True, True, 0))
        row = lambda: next(x for x in self.tasks("runs", "--sessions", "--json") if x["id"] == self.sid)
        self.assertEqual((row()["status"], row()["background"]), ("busy", "Waiting for an agent"))
        self.tasks("edit", "1", "--waiting", "a choice")
        self.assertEqual((row()["status"], row()["background"]), ("idle", ""), "what waits for the user does so whatever runs")

    def test_stop_ends_what_runs_in_the_background(self):
        self.project()
        self.fakes()
        self.env["FAKE_BACKGROUND"] = "60"
        self.sid = self.tasks("start", "--json", "1")["session"]
        self.held()
        self.tasks("stop", "1")
        r = self.until(lambda: (r := self.tasks("runs", "--json")[self.sid]) and not r["background"] and r)
        self.assertEqual((r["running"], r["status"]), (False, "done"))     # its turn had ended already
        self.assertIn("no turn running", self.tasks("stop", "1", ok=False).stderr)

    def test_a_held_claude_takes_the_new_mode(self):
        # A plan approved between turns (or Create plan again): the held Claude is told, not restarted
        self.project()
        log = self.fakes()
        self.env["FAKE_BACKGROUND"] = "60"
        self.sid = self.tasks("start", "--json", "--plan", "1")["session"]
        self.held()
        spec = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{self.sid}.json"
        s = json.loads(spec.read_text())
        spec.write_text(json.dumps(dict(s, mode="do")))
        self.tasks("say", "--json", "1", "Go on")
        self.calls(log, 2)
        controls = log.with_name("controls.jsonl")
        self.until(controls.exists)
        self.assertEqual([json.loads(l) for l in controls.read_text().splitlines()],
                         [{"subtype": "set_permission_mode", "mode": "auto"}])


if __name__ == "__main__":
    unittest.main()
