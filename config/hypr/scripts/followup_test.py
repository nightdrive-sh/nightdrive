#!/usr/bin/env python3
"""Claude's follow-ups (#5540): `followup` and its round (followup_round.py). What add reads and refuses, the card, the
rows kept under their lock, schedule's list and cancel taking them, and a round's end: counted, armed again, or gone
(its end met, its last round, its time up), news told and a quiet round not, a busy conversation tried again soon.
systemd, notifications and Ask Claude are stubbed: nothing here starts a timer or a Claude turn."""

import argparse
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


followup = load("followup")
sys.modules["followup"] = followup
import followup_round  # noqa: E402


def args(prompt="Is the print done?", **kw):
    base = dict(at=None, every=None, until=None, max=None, for_=None, notify=None, conv=None, json=True, card=False,
                prompt=prompt.split())
    base.update(kw)
    return argparse.Namespace(**base)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patches = [mock.patch.object(followup, "STATE", os.path.join(self.tmp.name, "f.json")),
                   mock.patch.object(followup, "CANCELLED", os.path.join(self.tmp.name, "c.json")),
                   mock.patch.object(followup.timers, "arm", return_value=(True, "")),
                   mock.patch.object(followup.timers, "systemctl"),
                   mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP": "", "NIGHTDRIVE_ASK_ID": ""})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.armed = followup.timers.arm

    def add(self, **kw):
        out = io.StringIO()
        with redirect_stdout(out):
            followup.cmd_add(args(**kw))
        return json.loads(out.getvalue())

    def stored(self):
        with followup.rows() as rs:
            return [dict(r) for r in rs]


class Spans(unittest.TestCase):
    def test_spans(self):
        for text, minutes in [("30", 30), ("90m", 90), ("2h", 120), ("1d12h", 2160), ("hourly", 60), ("daily", 1440),
                              ("1h30m", 90), ("45min", 45)]:
            self.assertEqual(followup.span_minutes(text), minutes, text)
        for text in ("", "soon", "h", "1x"):
            self.assertIsNone(followup.span_minutes(text), text)


class Build(unittest.TestCase):
    now = 1_800_000_000

    def build(self, **kw):
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP": "", "NIGHTDRIVE_ASK_ID": ""}):
            return followup.build(args(**kw), self.now)

    def test_once(self):
        r = self.build(at="2h")
        self.assertEqual((r["at"], r["every"], r["max"], r["ends"]), (self.now + 7200, None, 1, self.now + 7200))

    def test_every_defaults(self):
        r = self.build(every="1h")
        self.assertEqual((r["at"], r["every"], r["max"]), (self.now + 3600, 60, followup.DEFAULT_MAX))
        self.assertEqual(r["ends"], self.now + followup.DEFAULT_FOR * 60)

    def test_refused(self):
        for kw in ({}, {"every": "5m"}, {"at": "40d"}, {"every": "1h", "max": 0}, {"every": "1h", "for_": "60d"},
                   {"at": "3d", "every": "1h", "for_": "1d"}, {"at": "soon"}, {"at": "1h", "conv": "nope"}):
            with self.assertRaises(followup.Refused, msg=kw):
                self.build(**kw)
        with self.assertRaises(followup.Refused):
            followup.build(args(prompt="", at="1h"), self.now)

    def test_by_claude_in_its_conversation(self):
        conv = "12345678-1234-1234-1234-123456789abc"
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_ASK_ID": conv}):
            r = followup.build(args(every="1h"), self.now)
        self.assertEqual((r["by"], r["conv"]), ("claude", conv))

    def test_card_says_when_and_how_often(self):
        r = self.build(every="1h", until="the print is done")
        c = followup.card(r, self.now)
        self.assertIn("every hour", c["How often"])
        self.assertIn("the print is done", c["Ends when"])
        self.assertIn("new Ask Claude conversation", c["What happens"])
        self.assertIn("locked", c["What happens"])
        self.assertEqual(followup.card(self.build(at="1h"), self.now)["How often"], "once")


    def test_news_on_the_phone(self):
        """#6165: refused with what to turn on when no phone gets it, else the card says it goes there"""
        with mock.patch.object(followup.phone_notify, "missing", return_value="Turn Notifications on"):
            with self.assertRaisesRegex(followup.Refused, "Turn Notifications on"):
                followup.build(args(every="1h", notify="phone"), self.now)
        with mock.patch.object(followup.phone_notify, "missing", return_value=""):
            r = followup.build(args(every="1h", notify="phone"), self.now)
        self.assertIn("on your phone", followup.card(r, self.now)["What happens"])


class Rows(Base):
    def test_add_list_cancel_uncancel(self):
        row = self.add(every="1h", until="done")
        self.assertEqual((row["kind"], row["every"], row["runs"]), ("followup", 60, 0))
        self.armed.assert_called_once()
        self.assertIn(row["id"], self.armed.call_args[0][0])   # its timer, named for it and its time
        out = io.StringIO()
        with redirect_stdout(out):
            followup.cmd_list(argparse.Namespace(json=True))
        self.assertEqual([r["id"] for r in json.loads(out.getvalue())["followups"]], [row["id"]])
        with redirect_stdout(io.StringIO()):
            followup.cmd_cancel(argparse.Namespace(id=row["id"], json=True))
        self.assertEqual(self.stored(), [])
        with redirect_stdout(io.StringIO()):
            followup.cmd_uncancel(argparse.Namespace(id=row["id"], json=True))
        self.assertEqual([r["id"] for r in self.stored()], [row["id"]])

    def test_uncancel_after_its_time_takes_the_next_round(self):
        row = self.add(every="1h")
        with redirect_stdout(io.StringIO()):
            followup.cmd_cancel(argparse.Namespace(id=row["id"], json=True))
        with mock.patch.object(followup.time, "time", return_value=row["at_unix"] + 90 * 60):
            with redirect_stdout(io.StringIO()):
                followup.cmd_uncancel(argparse.Namespace(id=row["id"], json=True))
        self.assertEqual(self.stored()[0]["at"], row["at_unix"] + 2 * 3600)

    def test_schedule_lists_and_hands_over(self):
        import schedule_followups
        row = self.add(at="1h")
        with mock.patch.object(schedule_followups, "module", return_value=followup):
            self.assertEqual([r["id"] for r in schedule_followups.rows(time.time())], [row["id"]])
            self.assertTrue(schedule_followups.owns("cancel", row["id"]))
            self.assertFalse(schedule_followups.owns("uncancel", row["id"]))
            self.assertFalse(schedule_followups.owns("cancel", "00000000"))


class Tool(unittest.TestCase):
    def test_argv_read_as_meant(self):
        """followup_add's command, expanded as the server does, reads back as given: a prompt that looks like an option
        stays the prompt, and what Claude leaves out stays out."""
        sys.path.insert(0, os.path.join(HERE, "../../mcp"))
        import registry, run   # noqa: E401
        found, problems = registry.read_file(os.path.join(HERE, "../../mcp/tools/schedule.json"),
                                             os.path.join(HERE, "../../mcp"), None)
        self.assertFalse(problems)
        spec = {t.name: t for t in found}["followup_add"].spec
        for key in ("command", "card"):
            words = run.expand(spec[key], {"prompt": "--every 1m check", "every": "1h", "until": "done", "max": 3})
            self.assertEqual(words[:3], ["nightdrive", "followup", "add"])
            a = followup.parser().parse_args(words[2:])
            self.assertEqual((a.prompt, a.every, a.until, a.max, a.at, a.for_), (["--every 1m check"], "1h", "done", 3,
                                                                                None, None))


class Marks(unittest.TestCase):
    def test_marks(self):
        self.assertEqual(followup_round.mark("[done] It printed."), ("done", "It printed."))
        self.assertEqual(followup_round.mark("  [QUIET]\nStill 40 %."), ("quiet", "Still 40 %."))
        self.assertEqual(followup_round.mark("It is at 80 %."), ("news", "It is at 80 %."))

    def test_marks_match_the_view(self):
        # AskClaudeUnsure.js leaves out the same marks; setup.sh asks for them
        js = open(os.path.join(HERE, "../../quickshell/AskClaudeUnsure.js")).read()
        sh = open(os.path.join(HERE, "ask-claude.d/setup.sh")).read()
        for m in followup_round.MARKS:
            self.assertIn(m[1:-1], js)
            self.assertIn(m, sh)

    def test_round_prompt(self):
        r = {"prompt": "Check the print", "every": 60, "max": 10, "runs": 2, "until": "it is done"}
        self.assertEqual(followup_round.round_prompt(r),
                         "Follow-up (round 3 of at most 10, until: it is done): Check the print")
        self.assertEqual(followup_round.round_prompt({"prompt": "Look again"}), "Follow-up: Look again")


class Round(Base):
    conv = "12345678-1234-1234-1234-123456789abc"

    def setUp(self):
        super().setUp()
        self.told = []
        for name, fn in (("tell", lambda r, c, t, b: self.told.append((t, b))),):
            p = mock.patch.object(followup_round, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def fire(self, rid, answer="", code=0, status="done"):
        with mock.patch.object(followup_round, "start", return_value=(code, self.conv if code == 0 else "busy", 0)), \
             mock.patch.object(followup_round, "wait", return_value=(status, answer)), \
             redirect_stdout(io.StringIO()):
            followup_round.fire(followup, rid)

    def test_news_counts_and_arms_the_next(self):
        row = self.add(every="1h")
        self.armed.reset_mock()
        with mock.patch.object(followup_round.time, "time", return_value=row["at_unix"] + 5):
            self.fire(row["id"], "It is at 80 %.")
        r = self.stored()[0]
        self.assertEqual((r["runs"], r["at"], r["conv"]), (1, row["at_unix"] + 3600, self.conv))
        self.assertNotIn("state", r)
        self.armed.assert_called_once()
        self.assertEqual(self.told, [("Follow-up: Is the print done?", "It is at 80 %.")])

    def test_quiet_says_nothing(self):
        row = self.add(every="1h")
        self.fire(row["id"], "[quiet] Still 40 %.")
        self.assertEqual(self.told, [])
        self.assertEqual(self.stored()[0]["runs"], 1)

    def test_done_ends_it(self):
        row = self.add(every="1h")
        self.fire(row["id"], "[done] Printed.")
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.told, [("Follow-up done", "Printed.")])

    def test_last_round_ends_and_says_so(self):
        row = self.add(every="1h", max=1)
        self.fire(row["id"], "[quiet] Nothing.")
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.told[0][0], "Follow-up ended")

    def test_once(self):
        row = self.add(at="30m")
        self.fire(row["id"], "Here it is.")
        self.assertEqual(self.stored(), [])

    def test_busy_tries_again_uncounted(self):
        row = self.add(every="1h")
        now = time.time()
        self.fire(row["id"], code=4)
        r = self.stored()[0]
        self.assertEqual(r["runs"], 0)
        self.assertAlmostEqual(r["at"], now + followup_round.RETRY * 60, delta=5)

    def test_cancelled_while_running_stays_gone(self):
        row = self.add(every="1h")

        def cancel_meanwhile(*a):
            with redirect_stdout(io.StringIO()):
                followup.cmd_cancel(argparse.Namespace(id=row["id"], json=True))
            return "done", "News."
        with mock.patch.object(followup_round, "start", return_value=(0, self.conv, 0)), \
             mock.patch.object(followup_round, "wait", side_effect=cancel_meanwhile), redirect_stdout(io.StringIO()):
            followup_round.fire(followup, row["id"])
        self.assertEqual(self.stored(), [])

    def test_late_round_still_runs(self):
        """Asleep, logged out or busy at its time: a single round runs late, not dropped as expired (review)"""
        row = self.add(at="30m")
        with mock.patch.object(followup_round.time, "time", return_value=row["at_unix"] + 3 * 3600):
            self.fire(row["id"], "Here it is.")
        self.assertEqual(self.told, [("Follow-up: Is the print done?", "Here it is.")])
        self.assertEqual(self.stored(), [])

    def test_a_retry_past_its_end_still_runs(self):
        row = self.add(at="30m")
        self.fire(row["id"], code=4)
        self.assertEqual(len(self.stored()), 1)
        self.fire(row["id"], "Done now.")
        self.assertEqual(self.told[-1][1], "Done now.")

    def test_a_timer_that_fails_says_so_and_keeps_the_row(self):
        row = self.add(every="1h")
        self.armed.return_value = (False, "no manager")
        self.fire(row["id"], "News.")
        self.assertEqual(len(self.stored()), 1)
        self.assertIn("Follow-up paused", [t for t, _ in self.told])

    def test_a_round_running_isnt_started_twice(self):
        row = self.add(every="1h")
        with followup.rows() as rs:
            rs[0]["state"] = "due"
        with mock.patch.object(followup_round, "start") as start:
            followup_round.fire(followup, row["id"])
        start.assert_not_called()


class Notice(unittest.TestCase):
    def test_open_buttons_come_before_the_texts(self):
        """notify-send refuses options after -- (review): the Open buttons go before the row's -- TITLE BODY"""
        with mock.patch.object(followup_round.subprocess, "run") as run:
            followup_round.tell({"id": "0a1b2c3d", "notify": "notification"}, Round.conv, "T", "B")
        argv = run.call_args[0][0]
        script, rest = argv[argv.index("-c") + 1], argv[argv.index("-c") + 2:]
        self.assertLess(script.index("-w"), script.index('"$@"'))
        self.assertEqual(rest[0], Round.conv)
        self.assertEqual(rest[-3:], ["--", "T", "B"])


    def test_phone_only_when_asked(self):
        for notify, sent in (("phone", [mock.call("T", "B", "claude", "followup-0a1b2c3d", src="followup")]), ("notification", [])):
            with mock.patch.object(followup_round.subprocess, "run") as run, \
                    mock.patch.object(followup_round.phone_notify, "send", return_value=True) as send:
                followup_round.tell({"id": "0a1b2c3d", "notify": notify}, None, "T", "B")
            self.assertEqual(send.call_args_list, sent)
            self.assertEqual(run.call_args[0][0][0], "notify-send")       # and here, either way


class Outcome(unittest.TestCase):
    def test_reads_the_turns_end(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "events.jsonl")
            with open(path, "w") as f:
                f.write(json.dumps({"type": "result", "result": "old"}) + "\n")
                f.write(json.dumps({"type": "nightdrive_end", "status": "done"}) + "\n")
                f.write(json.dumps({"type": "nightdrive_turn", "prompt": "x"}) + "\n")
            self.assertEqual(followup_round.outcome(followup_round.read_from(path, 2)), (None, ""))
            with open(path, "a") as f:
                f.write("not json\n")
                f.write(json.dumps({"type": "result", "result": "[done] new"}) + "\n")
                f.write(json.dumps({"type": "nightdrive_end", "status": "done"}) + "\n")
            self.assertEqual(followup_round.outcome(followup_round.read_from(path, 2)), ("done", "[done] new"))


if __name__ == "__main__":
    unittest.main()
