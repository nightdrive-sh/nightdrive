#!/usr/bin/env python3
"""Needs you is what needs the user now (#3920): `.github/ci/check.py --test plugins/tasks/lib/needs_you_test.py`.
A question always shows; a reply leaves once read (`tasks seen`, seen.py) and comes back with the next turn; a task
moved later (Later, a due ahead) stays out until then unless it asks, a Ready or waiting one too (#4487); Seen takes
a reply or a broken turn out without changing the task, `seen --clear` its Undo (#4941). The window's rules are app/Status.js,
run here under Node; `tasks seen` and the rows' seen are cli.py's."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# -I leaves the test's own folder off the path: windowjs runs Status.js under Node
sys.path.insert(0, str(HERE))
from windowjs import NODE, status  # noqa: E402

NOW = "2026-11-30T09:30"


def task(**kw):
    return dict({"id": "u1", "title": "T", "done": False, "waiting": "", "due": None, "session": "s1", "last": "Done.",
                 "seen": None}, **kw)


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Rules(unittest.TestCase):
    AGENT = {"agent": True, "text": "Review", "at": 5000}
    COMMAND = {"agent": False, "text": "npm test", "at": 9000}

    def ran(self, t, works, waits=True, sessions=(), **run):
        """(kind, in Needs you, the row's words) of a run whose turn ended with works left running (#6345)"""
        run = dict({"running": False, "status": "done", "at": 1000, "background": works, "waits": waits, "waitedOut": 0}, **run)
        st = status([["state", t, list(sessions), {"s1": run}]])[0]
        return (st["kind"], *status([["needsYou", t, st, NOW], ["kindLabel", t, st]]))

    def test_claude_waiting_for_its_own_work(self):
        a, c = self.AGENT, self.COMMAND
        for works, words in (([a], "an agent"), ([a, a], "2 agents"), ([c], "a command"), ([c, c], "2 commands"),
                             ([a, c, c], "an agent and 2 commands")):
            self.assertEqual(self.ran(task(), works), ("background", False, "Waiting for " + words))
        # The bar's row of the same run, at rest or busy, doesn't change it
        for s in ("idle", "busy"):
            row = {"id": "s1", "address": "", "status": s, "since": 1, "last": "Done."}
            self.assertEqual(self.ran(task(), [a], sessions=[row])[:2], ("background", False))
        # With tasks inside open too: what it waits for, not only their count
        st = status([["state", task(), [], {"s1": {"status": "done", "background": [a], "waits": True}}, {"u1": {"done": 0, "total": 2}}]])[0]
        self.assertEqual((st["kind"], st["since"]), ("background", 5000))
        # In Running meanwhile, and nothing for Seen to take out
        self.assertEqual(status([["running", task(), st], ["seeable", task(), st, NOW], ["unread", task(), st]]), [True, False, False])

    def test_commands_that_ran_too_long_come_back(self):
        # runs.py's waits is off after 30 min: in Needs you, still saying what runs, and arrived then, not at its reply
        self.assertEqual(self.ran(task(), [self.COMMAND], waits=False),
                         ("replied", True, "Your turn · 1 command in the background"))
        st = {"kind": "replied", "last": "Done.", "ended": 1000, "waitedOut": 7000}
        self.assertEqual(status([["entered", task(), st, NOW]])[0], 7000)
        # Finished or broken off, it was there from its end
        for kind in ("done", "failed"):
            self.assertEqual(status([["entered", task(), dict(st, kind=kind), NOW]])[0], 1000)

    def test_what_waits_for_the_user_does_so_whatever_runs(self):
        beside = " · 1 agent in the background"
        for t, kind, words in ((task(ready=True), "ready", "Review"), (task(to_land=2, land_word="Land in dev"), "land", "Land in dev?"),
                               (task(plan_ready=True), "plan", "Plan ready"), (task(waiting="a choice"), "replied", "Your turn"),
                               (task(last="✅ Valmis: #1"), "done", "Finished")):
            self.assertEqual(self.ran(t, [self.AGENT]), (kind, True, words + beside))
        ask = {"tool": "AskUserQuestion", "at": 1}
        self.assertEqual(self.ran(task(), [self.AGENT], waits=False, running=True, ask=ask)[:2], ("asking", True))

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

    def test_ready_until_the_users_done(self):
        # Claude said it is done (#4054): in Needs you read or not, as Review (#4067), until the user's Done
        t = task(ready=True, seen={"last": "Done.", "at": 9e15}, due="2026-11-30")
        st = status([["state", t, [], {"s1": {"running": False, "status": "done", "at": 1234}}]])[0]
        self.assertEqual(st["kind"], "ready")
        self.assertTrue(self.needs(t, st))
        self.assertEqual(status([["kindLabel", t, st]])[0], "Review")
        self.assertFalse(self.needs(dict(t, done=True), st))
        # One without a session of its own here (a terminal's) too
        st = status([["state", task(ready=True, session=""), [], {}]])[0]
        self.assertEqual(st["kind"], "ready")
        # A session that works or asks again shows that
        st = status([["state", t, [], {"s1": {"running": True}}]])[0]
        self.assertEqual(st["kind"], "working")

    def test_a_plan_comes_back_after_a_turn(self):
        # #6233: plan_ready stays through a turn about the plan; the turn shows while it runs, asks or broke off unseen
        t = task(plan_ready=True, accepted=False)
        runs = [{"running": True}, {"running": True, "ask": {"tool": "AskUserQuestion", "at": 1}},
                {"running": False, "status": "done", "at": 1234}, {"running": False, "status": "cancelled", "at": 1234},
                {"running": False, "status": "error", "at": 1234}]
        got = status([["state", t, [], {"s1": r}] for r in runs])
        self.assertEqual([st["kind"] for st in got], ["working", "asking", "plan", "plan", "failed"])
        self.assertEqual(status([["planReady", t, st] for st in got]), [False, False, True, True, True],
                         "the page has Accept plan after a broken turn too")
        # A branch to land comes first in the state, its page's button is Accept plan all the same, as Ctrl+D is
        land = dict(t, to_land=1)
        st = status([["state", land, [], {"s1": runs[2]}]])[0]
        self.assertEqual((st["kind"], status([["planReady", land, st]])[0]), ("land", True))
        self.assertTrue(self.needs(dict(t, seen={"last": "Done.", "at": 9e15}), got[2]), "read or not")
        # The broken turn seen: the plan again
        st = status([["state", dict(t, seen={"last": "", "at": 2000}), [], {"s1": runs[-1]}]])[0]
        self.assertEqual(st["kind"], "plan")
        # A terminal's session at work, then at its prompt
        rows = [{"id": "s1", "address": "0xa1", "status": s, "last": ""} for s in ("busy", "idle")]
        self.assertEqual([st["kind"] for st in status([["state", t, [r], {}] for r in rows])], ["working", "plan"])

    def test_a_run_ended_while_the_sessions_scan_fails(self):
        # #5966: its row is kept as it was, at work or asking; the runs' own read says the turn has ended
        t = task(ready=True, last="✅ Valmis: #1")
        ended = {"s1": {"running": False, "status": "done", "at": 1234}}
        for was in ("busy", "waiting"):
            row = {"id": "s1", "address": "", "status": was, "last": ""}
            got = status([["state", t, [row], ended], ["state", dict(t, ready=False), [row], ended],
                          ["state", t, [dict(row, address="0xa1", status="busy")], ended]])
            self.assertEqual([st["kind"] for st in got], ["ready", "done", "working"])   # a terminal's goes on

    def test_a_branch_waiting_to_land_until_it_has(self):
        # #4066: the run ended without asking; Needs you has it, read or not, by its button's word
        t = task(to_land=2, land_word="Land in dev", ready=True, seen={"last": "Done.", "at": 9e15}, due="2026-11-30")
        st = status([["state", t, [], {"s1": {"running": False, "status": "done", "at": 1234}}]])[0]
        self.assertEqual((st["kind"], st["landWord"]), ("land", "Land in dev"))
        self.assertTrue(self.needs(t, st))
        self.assertEqual(status([["kindLabel", t, st], ["labelWith", st]]), ["Land in dev?", "Land in dev?"])
        # A timed-out run's words in waiting stay its line; a session that works or asks again shows that
        self.assertEqual(status([["state", dict(t, waiting="Try or Land"), [], {}]])[0]["kind"], "land")
        st = status([["state", t, [], {"s1": {"running": True, "ask": {"tool": "AskUserQuestion"}}}]])[0]
        self.assertEqual(st["kind"], "asking")
        # Landed (to_land gone), it is Ready; done, nothing waits
        st = status([["state", dict(t, to_land=0), [], {"s1": {"running": False, "status": "done"}}]])[0]
        self.assertEqual(st["kind"], "ready")
        self.assertFalse(self.needs(dict(t, done=True), {"kind": "done", "ended": 1}))

    def test_closed_session_by_its_last_line(self):
        # A terminal's session that has closed: its turn's end isn't known, so the line read stands for it
        st = {"kind": "done", "last": "✅ Valmis: #1", "ended": 0}
        self.assertFalse(self.needs(task(seen={"last": "✅ Valmis: #1", "at": 5}), st))
        self.assertTrue(self.needs(task(seen={"last": "Something else", "at": 5}), st))

    def test_waiting_shows_even_read(self):
        t = task(waiting="A yes to land", due="2026-11-30", seen={"last": "Done.", "at": 9e15})
        self.assertTrue(self.needs(t, {"kind": "replied", "last": "Done.", "ended": 1}))
        self.assertTrue(self.needs(dict(t, session=""), {"kind": ""}))

    def test_ready_waits_for_its_due(self):
        # #4487: #4466 was Ready in the morning but needed Jari at home at 18. Due two hours on, it is out of Needs you
        # and its count, its label says when; as the clock passes the due it comes, Review again, and a day's due
        # today hides nothing
        t = task(ready=True, due="2026-11-30T11:30", due_label="Today 11:30", seen={"last": "Done.", "at": 9e15})
        runs = {"s1": {"running": False, "status": "done", "at": 1234}}
        st, = status([["state", t, [], runs, None, NOW]])
        self.assertEqual(st["heldUntil"], "at 11:30")
        self.assertFalse(self.needs(t, st))
        self.assertEqual(status([["kindLabel", t, st], ["labelWith", st]]), ["Needs you at 11:30"] * 2)
        count, = status([["sources", [t], [], {"u1": st}, NOW[:10], NOW]])
        self.assertEqual(count[0]["count"], 0)
        later = "2026-11-30T11:30"
        st, = status([["state", t, [], runs, None, later]])
        self.assertNotIn("heldUntil", st)
        self.assertTrue(self.needs(t, st, later))
        self.assertEqual(status([["kindLabel", t, st]])[0], "Review")
        count, = status([["sources", [t], [], {"u1": st}, later[:10], later]])
        self.assertEqual(count[0]["count"], 1)
        self.assertTrue(self.needs(dict(t, due="2026-11-30"), status([["state", dict(t, due="2026-11-30"), [], runs]])[0]))
        # Waiting, a branch to land, a plan and uncommitted files wait the same; another day's due by its label
        w = task(waiting="Print the cube", session="", due="2026-12-01", due_label="Tomorrow")
        st, = status([["state", w, [], {}, None, NOW]])
        self.assertFalse(self.needs(w, st))
        self.assertEqual(status([["kindLabel", w, st]])[0], "Needs you tomorrow")
        for kind in ("land", "plan", "uncommitted"):
            self.assertFalse(self.needs(task(due="2026-11-30T10:30"), {"kind": kind}))
        # A question never waits: the run is held up on it
        self.assertTrue(self.needs(task(ready=True, due="2026-11-30T11:30"), {"kind": "asking"}))

    def test_held_arrives_as_its_due(self):
        # Ready since the morning, held till 11:30: it comes after one Ready at 10:00, not before it (#4487)
        a = task(id="a", number=1, ready=True, ready_at="20261130T060000Z", due="2026-11-30T11:30")
        b = task(id="b", number=2, ready=True, ready_at="20261130T080000Z")
        later = "2026-11-30T12:00"
        ids = status([["(ts, n) => byArrival(ts, {a: {kind: 'ready'}, b: {kind: 'ready'}}, n).map(t => t.id)", [a, b], later]])[0]
        self.assertEqual(ids, ["b", "a"])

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
                              ["shown", {"kind": "needs"}, tasks, states, "2026-11-30", NOW]])
        self.assertEqual(rows[0]["count"], 1)
        self.assertEqual([t["id"] for t in shown], ["a"])

    def test_oldest_arrival_first(self):
        # #4083: by when each came to the list, so a new question or Ready comes last; the same lists in the same
        # order again (a restart reads the same stamps) whatever order the store gives
        ms = 1_764_000_000_000      # 2025-11-24, a base for the ends below
        tasks = [
            task(id="ask", number=1),                                          # a question asked last
            task(id="ready", number=2, ready=True, ready_at="20251124T163000Z", session=""),   # ms + 30 min
            task(id="wait", number=3, waiting="your yes", waiting_at="20251124T161000Z", session=""),  # ms + 10 min
            task(id="reply", number=4),                                        # unread since ms + 20 min
            task(id="land", number=5, ready=True, ready_at="20251124T170000Z", to_land=1, land_at=ms + 5 * 60000),
            task(id="unknown", number=6),                                      # a closed terminal's reply
        ]
        states = {"ask": {"kind": "asking", "ask": {"at": ms + 50 * 60000}},
                  "ready": {"kind": "ready"}, "wait": {"kind": ""},
                  "reply": {"kind": "replied", "last": "Done.", "ended": ms + 20 * 60000},
                  "land": {"kind": "land"}, "unknown": {"kind": "done", "last": "✅", "ended": 0}}
        view = ["shown", {"kind": "needs"}, tasks, states, "2025-11-24", NOW]
        again = ["shown", {"kind": "needs"}, list(reversed(tasks)), states, "2025-11-24", NOW]
        order = ["unknown", "land", "wait", "reply", "ready", "ask"]
        self.assertEqual([[t["id"] for t in r] for r in status([view, again])], [order, order])

    def test_rows_keep_their_places_while_the_view_stays(self):
        # #4195: landed, a row's Ready may be newer than its wait to land; while Needs you is open it keeps its place
        # (the order as last shown), so Done comes where Land was. New rows come after, gone ones drop
        rows = [task(id=i) for i in ("b", "c", "d", "a")]
        self.assertEqual([[t["id"] for t in r] for r in status([
            ["keepPlaces", rows, ["a", "b", "x", "c"]],
            ["keepPlaces", rows, []],
        ])], [["a", "b", "c", "d"], ["b", "c", "d", "a"]])

    def test_arrival_by_the_earliest_reason_that_holds(self):
        ms = 1_764_000_000_000
        # Waiting since ms + 10 min with a reply unread since a minute before ms: the reply's, the earlier; once
        # read, the reply isn't a reason any more, and the waiting's counts
        t = task(waiting="your yes", waiting_at="20251124T161000Z")
        reply = {"kind": "replied", "last": "Done.", "ended": ms - 60000}
        self.assertEqual(status([["entered", t, reply, NOW],
                                 ["entered", dict(t, seen={"last": "Done.", "at": ms}), reply, NOW]]),
                         [ms - 60000, ms + 10 * 60000])
        # A question in a terminal's session: when its status changed; a run's: when it asked
        self.assertEqual(status([["entered", task(), {"kind": "permission", "ended": ms}, NOW]]), [ms])
        # Nothing known
        self.assertEqual(status([["entered", task(), {"kind": "asking"}, NOW]]), [0])

    def test_seen_takes_a_reply_or_a_broken_turn_out(self):
        # Seen (#4941): the row's and page's button, for what a mark clears; the task itself is left as it is
        marked = task(seen={"last": "Done.", "at": 2000})
        for kind in ("replied", "done", "failed"):
            st = {"kind": kind, "last": "Done.", "ended": 1000}
            got = status([["seeable", task(), st, NOW], ["needsYou", marked, st, NOW], ["seeable", marked, st, NOW],
                          ["needsYou", marked, dict(st, ended=3000), NOW]])
            self.assertEqual(got, [True, False, False, True], kind)     # the next turn brings it back

    def test_seen_only_where_it_clears(self):
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        cases = [[task(waiting="Commit?"), st], [task(done=True), st], [task(due="2026-12-06"), st]] + \
                [[task(), {"kind": k}] for k in ("asking", "permission", "ready", "land", "plan", "uncommitted", "working",
                                               "effort", "waits", "")]
        self.assertEqual(status([["seeable", t, s, NOW] for t, s in cases]), [False] * len(cases))

    def test_a_run_ending_with_a_due_ahead_waits_for_it(self):
        # #4941: a run that checked upstream and moved its task's due on, ending with nothing for the user, isn't in
        # Needs you until that day, whichever way it ended; then it is, with Seen
        for kind in ("replied", "done", "failed"):
            st = {"kind": kind, "last": "Moved the due to 4.1.2027.", "ended": 1000}
            t = task(due="2027-01-04")
            self.assertEqual(status([["needsYou", t, st, NOW], ["needsYou", t, st, "2027-01-04T08:00"],
                                     ["seeable", t, st, "2027-01-04T08:00"]]), [False, True, True], kind)

    def test_unread(self):
        st = {"kind": "replied", "last": "Done.", "ended": 1000}
        self.assertEqual(status([["unread", task(), st], ["unread", task(seen={"last": "", "at": 1000}), st],
                                 ["unread", task(), {"kind": "asking"}]]), [True, False, False])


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

    def test_clear_undoes_seen(self):
        # Seen's Undo (#4941): the mark taken away, the reply unread again; a task without one stays without
        t = self.ok("add", "--list", "Deck", "Read me")
        self.ok("seen", "--last=Done.", str(t["number"]))
        self.assertIsNone(self.ok("seen", "--clear", str(t["number"]))["seen"])
        self.assertIsNone(self.ok("seen", "--clear", str(t["number"]))["seen"])
        self.assertNotIn(t["id"], json.loads((self.state / "nightdrive/tasks/seen.json").read_text()))
        # An old Undo leaves a newer mark (the next reply read since): --at names the one Seen made
        old = self.ok("seen", "--last=Done.", str(t["number"]))["seen"]["at"]
        newer = self.ok("seen", "--last=Next.", str(t["number"]))["seen"]
        if newer["at"] != old:
            self.assertEqual(self.ok("seen", "--clear", f"--at={old}", str(t["number"]))["seen"], newer)
        self.assertIsNone(self.ok("seen", "--clear", f"--at={newer['at']}", str(t["number"]))["seen"])

    def test_seen_in_a_batch(self):
        # Seen on the marked rows is one batch (#4941), its Undo another
        ts = [self.ok("add", "--list", "Deck", f"T{n}") for n in range(2)]
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "batch", "--json"], capture_output=True, text=True,
                           env=self.env, timeout=30, input=json.dumps([["seen", "--last=Done.", t["id"]] for t in ts]))
        res = json.loads(p.stdout)["results"]
        self.assertEqual([r["seen"]["last"] for r in res], ["Done.", "Done."])
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "batch", "--json"], capture_output=True, text=True,
                           env=self.env, timeout=30,
                           input=json.dumps([["seen", "--clear", f"--at={r['seen']['at']}", r["id"]] for r in res]))
        self.assertEqual([r["seen"] for r in json.loads(p.stdout)["results"]], [None, None])

    def test_unknown_task(self):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), "seen", "999"], capture_output=True, text=True,
                           env=self.env, timeout=30)
        self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
