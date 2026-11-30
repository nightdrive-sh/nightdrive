#!/usr/bin/env python3
"""Needs you is what needs the user now (#3920): `.github/ci/check.py --test plugins/tasks/lib/needs_you_test.py`.
A question always shows; a reply leaves once read (`tasks seen`, seen.py) and comes back with the next turn; a task
moved later (Later, a due ahead) stays out until then unless it waits or asks. The window's rules are app/Status.js,
run here under Node; `tasks seen` and the rows' seen are cli.py's."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATUS = HERE.parent / "app/Status.js"
NODE = shutil.which("node")
NOW = "2026-11-30T09:30"


def status(calls):
    """Each [function, args…] of Status.js, run under Node: their results in order"""
    src = STATUS.read_text(encoding="utf-8").replace(".pragma library", "")
    prog = src + "\nconst calls = " + json.dumps(calls) + ";\n" \
        + "process.stdout.write(JSON.stringify(calls.map(c => eval(c[0])(...c.slice(1)))))\n"
    p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


def task(**kw):
    return dict({"id": "u1", "title": "T", "done": False, "waiting": "", "due": None, "session": "s1", "last": "Done.",
                 "seen": None}, **kw)


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Rules(unittest.TestCase):
    def needs(self, t, st, now=NOW):
        return status([["needsYou", t, st, now]])[0]

    def test_question_always_shows(self):
        for kind in ("asking", "permission"):
            self.assertTrue(self.needs(task(due="2026-12-06", seen={"last": "Done.", "at": 9e15}), {"kind": kind}))

    def test_reply_until_read(self):
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        self.assertTrue(self.needs(task(), st))
        self.assertFalse(self.needs(task(seen={"last": "Done.", "at": 2000}), st))
        # The next turn brings it back
        self.assertTrue(self.needs(task(seen={"last": "Done.", "at": 2000}), dict(st, ended=3000)))

    def test_finished_until_read(self):
        st = {"kind": "done", "last": "✅ Valmis: #1", "ended": 1000}
        self.assertTrue(self.needs(task(), st))
        self.assertFalse(self.needs(task(seen={"last": "", "at": 1000}), st))

    def test_closed_session_by_its_last_line(self):
        # A terminal's session that has closed: its turn's end isn't known, so the line read stands for it
        st = {"kind": "done", "last": "✅ Valmis: #1", "ended": 0}
        self.assertFalse(self.needs(task(seen={"last": "✅ Valmis: #1", "at": 5}), st))
        self.assertTrue(self.needs(task(seen={"last": "Something else", "at": 5}), st))

    def test_waiting_shows_even_read_or_later(self):
        t = task(waiting="A yes to land", due="2026-12-06", seen={"last": "Done.", "at": 9e15})
        self.assertTrue(self.needs(t, {"kind": "replied", "last": "Done.", "ended": 1}))
        self.assertTrue(self.needs(dict(t, session=""), {"kind": ""}))

    def test_moved_later(self):
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        self.assertFalse(self.needs(task(due="2026-12-06"), st))          # a day ahead
        self.assertFalse(self.needs(task(due="2026-11-30T10:30"), st))    # Later: an hour on
        self.assertTrue(self.needs(task(due="2026-11-30T09:00"), st))     # its time has come
        self.assertTrue(self.needs(task(due="2026-11-30"), st))           # today, without a time
        self.assertTrue(self.needs(task(due="2026-12-06"), st, "2026-12-06T08:00"))
        self.assertFalse(self.needs(task(due="2026-12-06"), {"kind": "failed"}))

    def test_others_never(self):
        for kind in ("", "working", "stopped", "closed"):
            self.assertFalse(self.needs(task(), {"kind": kind}))
        self.assertFalse(self.needs(task(done=True, waiting="x"), {"kind": "replied", "last": "Done.", "ended": 1}))
        # A done task's session that still asks (#3904)
        self.assertTrue(self.needs(task(done=True), {"kind": "asking"}))

    def test_state_ended(self):
        # A turn run inside Tasks ends at its run's at (ms); a terminal's as its status last changed (s)
        run = status([["state", task(), [], {"s1": {"running": False, "status": "done", "at": 1234}}]])[0]
        self.assertEqual((run["kind"], run["ended"]), ("replied", 1234))
        live = [{"id": "s1", "status": "idle", "since": 7, "last": "Ok", "address": "0x1"}]
        term = status([["state", task(), live, {}]])[0]
        self.assertEqual((term["kind"], term["ended"]), ("replied", 7000))

    def test_count_and_view_agree(self):
        tasks = [task(id="a"), task(id="b", due="2026-12-06"), task(id="c", seen={"last": "Done.", "at": 2000})]
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        states = {t["id"]: st for t in tasks}
        rows, shown = status([["sources", tasks, [], states, "2026-11-30", NOW],
                              ["shown", {"kind": "needs"}, tasks, states, "2026-11-30", None, NOW]])
        self.assertEqual(rows[0]["count"], 1)
        self.assertEqual([t["id"] for t in shown], ["a"])

    def test_unread(self):
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        self.assertEqual(status([["unread", task(), st], ["unread", task(seen={"last": "", "at": 1000}), st],
                                 ["unread", task(), {"kind": "asking"}]]), [True, False, False])


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class ToReview(unittest.TestCase):
    """To review (#3954): a done task's report (its last line, its attachments) until its page is opened"""
    TODAY = "2026-11-30"

    def review(self, t, st):
        return status([["toReview", t, st, self.TODAY]])[0]

    def done(self, **kw):
        return task(**dict({"done": True, "completed": "2026-11-30T11:00", "last": "✅ Valmis: #1"}, **kw))

    def test_done_today_unread(self):
        st = {"kind": "done", "last": "✅ Valmis: #1", "ended": 1000}
        self.assertTrue(self.review(self.done(), st))
        self.assertFalse(self.review(self.done(seen={"last": "", "at": 2000}), st))
        self.assertFalse(self.review(task(), st))                       # not done: Needs you's

    def test_report_needed(self):
        none = {"kind": "", "last": ""}
        self.assertFalse(self.review(self.done(session="", last=""), none))       # done by hand
        self.assertTrue(self.review(self.done(session="", last="", files=2), none))

    def test_older_ones_left(self):
        st = {"kind": "done", "last": "✅", "ended": 1000}
        self.assertTrue(self.review(self.done(completed="2026-11-24T10:00"), st))
        self.assertFalse(self.review(self.done(completed="2026-11-23T10:00"), st))

    def test_unread_marks_a_done_one(self):
        st = {"kind": "closed", "last": "✅ Valmis: #1", "ended": 0}
        self.assertEqual(status([["unread", self.done(), st],
                                 ["unread", self.done(seen={"last": "✅ Valmis: #1", "at": 5}), st]]), [True, False])

    def test_sidebar_and_view(self):
        tasks = [self.done(id="a", completed="2026-11-30T10:00"), self.done(id="b", completed="2026-11-30T11:00"),
                 self.done(id="c", seen={"last": "", "at": 2000})]
        st = {"kind": "done", "last": "✅", "ended": 1000}
        states = {t["id"]: st for t in tasks}
        rows, shown = status([["sources", tasks, [], states, self.TODAY, NOW],
                              ["shown", {"kind": "review"}, tasks, states, self.TODAY, None, NOW]])
        self.assertEqual((rows[1]["kind"], rows[1]["name"], rows[1]["count"]), ("review", "To review", 2))
        self.assertEqual([t["id"] for t in shown], ["b", "a"])         # the newest first


class Seen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.state = home / "state"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(self.state),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, *argv):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), argv[0], "--json", *argv[1:]], capture_output=True,
                           text=True, env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_seen_marks_the_row(self):
        t = self.ok("add", "--list", "Deck", "Read me")
        self.assertIsNone(t["seen"])
        r = self.ok("seen", "--last=- a line with a dash", str(t["number"]))
        self.assertEqual(r["seen"]["last"], "- a line with a dash")
        self.assertGreater(r["seen"]["at"], 0)
        row = next(x for x in self.ok("list", "--view", "all")["tasks"] if x["id"] == t["id"])
        self.assertEqual(row["seen"], r["seen"])
        # In the state folder, not the task's file, which other apps sync
        self.assertTrue((self.state / "nightdrive/tasks/seen.json").is_file())
        self.assertNotIn("dash", "".join(p.read_text() for p in (Path(self.tmp.name) / "tasks").rglob("*.ics")))

    def test_several_at_once(self):
        # To review's Mark all seen: each its own line, in one write
        a, b = self.ok("add", "--list", "Deck", "One"), self.ok("add", "--list", "Deck", "Two")
        out = self.ok("seen", a["id"], str(b["number"]))
        self.assertEqual(out["count"], 2)
        self.assertTrue(all(r["seen"] for r in out["tasks"]))
        rows = {x["id"]: x for x in self.ok("list", "--view", "all")["tasks"]}
        self.assertTrue(rows[a["id"]]["seen"] and rows[b["id"]]["seen"])
        self.assertEqual(rows[a["id"]]["files"], 0)

    def test_unknown_task(self):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "seen", "999"], capture_output=True, text=True,
                           env=self.env, timeout=30)
        self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
