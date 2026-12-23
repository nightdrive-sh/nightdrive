#!/usr/bin/env python3
"""remind's rules (#3118): `python3 config/hypr/scripts/remind_test.py`. Minutes as typed, the state file kept under its
lock, a cancelled reminder never told, and at login the missed ones told and the waiting ones armed again. systemd and the
banner are stubbed: nothing here starts a timer or shows anything."""

import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("remind", os.path.join(HERE, "remind"))
remind = importlib.util.module_from_spec(importlib.util.spec_from_loader("remind", loader))
loader.exec_module(remind)
REAL_TELL = remind.tell   # Timers stubs it on the module; Open puts it back, to test the path that keeps one open


class Minutes(unittest.TestCase):
    def test_forms(self):
        for text, n in [("15", 15), ("90m", 90), ("2h", 120), ("1h30m", 90), ("1h 30m", 90), ("45min", 45), ("10080", 10080)]:
            self.assertEqual(remind.parse_minutes(text), n, text)

    def test_refused(self):
        for text in ["0", "", "h", "m", "-5", "1.5", "10081", "soon", "2d"]:
            self.assertIsNone(remind.parse_minutes(text), text)


class Clock(unittest.TestCase):
    def test_next_such_time(self):
        import datetime
        now = datetime.datetime(2026, 11, 18, 22, 30).timestamp()
        at = lambda t: datetime.datetime.fromtimestamp(remind.when(t, now))
        self.assertEqual(at("22:45"), datetime.datetime(2026, 11, 18, 22, 45))
        self.assertEqual(at("22.45"), datetime.datetime(2026, 11, 18, 22, 45))
        self.assertEqual(at("9:05"), datetime.datetime(2026, 11, 19, 9, 5))     # passed today: tomorrow
        self.assertEqual(at("22:30"), datetime.datetime(2026, 11, 19, 22, 30))  # now is past too
        self.assertEqual(remind.when("60", now), now + 3600)                    # a plain number stays minutes
        for t in ["24:00", "22:60", "22:5", "2245"[:0], "x:10"]:
            self.assertIsNone(remind.clock_time(t, now), t)


class Timers(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        remind.STATE = os.path.join(self.dir.name, "reminders.json")
        remind.CANCELLED = os.path.join(self.dir.name, "reminders-cancelled.json")   # never the user's own
        remind.RULES = os.path.join(self.dir.name, "rules.json")                      # nor their rules
        remind.screen_locked = lambda: False
        self.armed, self.disarmed, self.told, self.active = [], [], [], set()
        remind.arm = lambda r: (self.armed.append(r["id"]), (True, ""))[1]
        remind.disarm = self.disarmed.append
        remind.armed = lambda rid: rid in self.active
        remind.tell = lambda rid, message, note, tries=1, again=False, signal=None, row=None: self.told.append((message, note))
        remind.remind_open.OPEN = os.path.join(self.dir.name, "reminders-open.json")   # never the user's own
        remind.remind_open.DONE = os.path.join(self.dir.name, "reminders-done.json")

    def tearDown(self):
        self.dir.cleanup()

    def run_cmd(self, fn, **kw):
        fn(types.SimpleNamespace(json=True, **kw))

    def rows(self):
        with remind.state() as rows:
            return list(rows)

    def test_add_list_cancel(self):
        self.run_cmd(remind.cmd_add, when="10", message=["Tea", "is", "ready"])
        self.run_cmd(remind.cmd_add, when="5", message=[])
        rows = self.rows()
        self.assertEqual([r["message"] for r in rows], ["Tea is ready", remind.DEFAULT_MESSAGE])
        self.assertEqual(self.armed, [r["id"] for r in rows])
        self.run_cmd(remind.cmd_cancel, id=rows[0]["id"])
        self.assertEqual(self.disarmed, [rows[0]["id"]])
        self.assertEqual([r["id"] for r in self.rows()], [rows[1]["id"]])

    def test_put_back_at_its_time(self):
        """Claude's cancel undone: the same time and message again (remind add @UNIX)."""
        at = int(time.time()) + 600
        self.run_cmd(remind.cmd_add, when=f"@{at}", message=["Back"])
        self.assertEqual([(r["at"], r["message"]) for r in self.rows()], [(at, "Back")])
        with self.assertRaises(SystemExit):
            self.run_cmd(remind.cmd_add, when=f"@{int(time.time()) - 5}", message=["Too late"])

    def test_cancel_undone_gives_the_same_row(self):
        """Claude's cancel undone (remind uncancel): the same row, also an event's, which has no @UNIX to add back."""
        self.run_cmd(remind.cmd_add, when="10", message=["Tea"])
        rid = self.rows()[0]["id"]
        self.run_cmd(remind.cmd_cancel, id=rid)
        self.run_cmd(remind.cmd_uncancel, id=rid)
        self.assertEqual([(r["id"], r["message"]) for r in self.rows()], [(rid, "Tea")])
        self.assertEqual(self.armed, [rid, rid])
        with self.assertRaises(SystemExit):   # once only
            self.run_cmd(remind.cmd_uncancel, id=rid)

    def test_no_uncancel_once_its_time_passed(self):
        self.run_cmd(remind.cmd_add, when="5", message=["Late"])
        rid = self.rows()[0]["id"]
        self.run_cmd(remind.cmd_cancel, id=rid)
        real = time.time
        remind.time.time = lambda: real() + 3600
        try:
            with self.assertRaises(SystemExit):
                self.run_cmd(remind.cmd_uncancel, id=rid)
        finally:
            remind.time.time = real
        self.assertEqual(self.rows(), [])

    def test_fire_tells_once(self):
        self.run_cmd(remind.cmd_add, when="1", message=["Call back"])
        rid = self.rows()[0]["id"]
        self.run_cmd(remind.cmd_fire, id=rid)
        self.run_cmd(remind.cmd_fire, id=rid)          # a second run (a restart) says nothing again
        self.assertEqual([t[0] for t in self.told], ["Call back"])
        self.assertEqual(self.rows(), [])

    def test_cancelled_never_told(self):
        self.run_cmd(remind.cmd_add, when="1", message=["Gone"])
        rid = self.rows()[0]["id"]
        self.run_cmd(remind.cmd_cancel, id="all")
        self.run_cmd(remind.cmd_fire, id=rid)
        self.assertEqual(self.told, [])

    def test_restore_after_login(self):
        now = int(time.time())
        rows = [{"id": "aa", "at": now - 600, "message": "Missed"},
                {"id": "bb", "at": now + 600, "message": "Waiting, timer gone"},
                {"id": "cc", "at": now + 900, "message": "Waiting, timer still there"}]
        with open(remind.STATE, "w") as f:
            json.dump({"reminders": rows}, f)
        self.active = {"cc"}
        with mock.patch.object(remind.remind_open, "came"), \
                mock.patch.object(remind.remind_open, "banner",
                                  lambda rid, m, n, tries=1: (self.told.append((m, n)), True)[1]):
            self.run_cmd(remind.cmd_restore)
        self.assertEqual([t[0] for t in self.told], ["Missed"])
        self.assertIn("Missed", self.told[0][1])
        self.assertEqual(self.armed, ["bb"])
        self.assertEqual([r["id"] for r in self.rows()], ["bb", "cc"])

    def test_old_file_moved_into_the_rules_once(self):
        """A machine that updates (#3762): reminders.json's rows become rules, the file *.migrated, nothing twice."""
        at = int(time.time()) + 600
        with open(remind.STATE, "w") as f:
            json.dump({"reminders": [{"id": "aa", "at": at, "message": "Tea"},
                                     {"id": "bb", "on": "wake", "added": at - 900, "message": "Stretch"}]}, f)
        self.assertEqual([r["id"] for r in self.rows()], ["aa", "bb"])
        self.assertFalse(os.path.exists(remind.STATE))
        self.assertTrue(os.path.exists(remind.STATE + ".migrated"))
        with open(remind.RULES) as f:
            rules = json.load(f)["rules"]
        self.assertEqual([(r["id"], r["on"], r["once"]) for r in rules],
                         [("remind-aa", "timer.fired", True), ("remind-bb", "wake", True)])
        self.assertEqual(rules[0]["if"], [{"field": "rule", "op": "eq", "value": "remind-aa"}])
        self.assertEqual(rules[0]["do"], [{"type": "remind", "text": "Tea", "note": ""}])
        os.replace(remind.STATE + ".migrated", remind.STATE)     # a crash before the rename: no row twice
        self.assertEqual([r["id"] for r in self.rows()], ["aa", "bb"])

    def test_fire_waits_for_the_unlock(self):
        """A timer armed before #3762 runs `remind fire`: under the lock it is marked, told only once unlocked."""
        self.run_cmd(remind.cmd_add, when="1", message=["Locked"])
        rid = self.rows()[0]["id"]
        remind.screen_locked = lambda: True
        seen = []
        remind.wait_for_unlock = lambda: (seen.append(self.rows()[0]["state"]), True)[1]
        self.run_cmd(remind.cmd_fire, id=rid)
        self.assertEqual(seen, ["unlock"])
        self.assertEqual([t[0] for t in self.told], ["Locked"])
        self.assertEqual(self.rows(), [])

    def test_broken_state_file(self):
        with open(remind.STATE, "w") as f:
            f.write("{not json")
        self.run_cmd(remind.cmd_add, when="3", message=["Fresh"])
        self.assertEqual([r["message"] for r in self.rows()], ["Fresh"])


class Open(unittest.TestCase):
    """A reminder that came stays open until Done (#4268): remind tell keeps it, done takes it away, later makes it
    wait again with its id, closed leaves it open. The banner is stubbed: rang records what it would have shown."""
    run_cmd, rows, tearDown = Timers.run_cmd, Timers.rows, Timers.tearDown   # Timers' set-up, not its tests

    def setUp(self):
        Timers.setUp(self)
        remind.tell = REAL_TELL
        self.rang, self.notified, self.banner_up = [], [], True
        ro = remind.remind_open
        self.patch(ro, "banner", lambda rid, m, n, tries=1: (self.rang.append((rid, m, n)), self.banner_up)[1])
        self.patch(ro, "notify", lambda m, n="", r=None: self.notified.append((m, n)))

    def patch(self, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, old)

    def cli(self, *argv):
        self.patch(sys, "argv", ["remind", *argv])
        import builtins
        printed, real = [], builtins.print
        builtins.print = lambda *a, **k: printed.append(a[0]) if not k.get("file") else None
        try:
            remind.main()
        except SystemExit as e:
            return ("exit", e.code)
        finally:
            builtins.print = real
        return json.loads(printed[-1]) if printed and printed[-1][:1] in "{[" else printed

    def fired(self, message="Receipts to Fennoa"):
        self.run_cmd(remind.cmd_add, when="1", message=[message])
        rid = self.rows()[0]["id"]
        self.run_cmd(remind.cmd_fire, id=rid)
        return rid

    def test_fired_stays_open_until_done(self):
        rid = self.fired()
        self.assertEqual(self.rang, [(rid, "Receipts to Fennoa", "")])
        self.assertEqual(self.rows(), [])                                  # no longer waiting…
        opened = self.cli("open", "--json")["reminders"]
        self.assertEqual([(r["id"], r["state"], r["message"], r["closed"]) for r in opened],
                         [(rid, "open", "Receipts to Fennoa", None)])     # …but open
        self.assertAlmostEqual(opened[0]["came_unix"], time.time(), delta=5)
        self.assertEqual(self.cli("open", "--json"), {"reminders": opened})   # reading it changes nothing
        done = self.cli("done", rid, "--json")
        self.assertEqual(done["done"]["id"], rid)
        self.assertEqual(self.cli("open", "--json"), {"reminders": []})
        self.assertEqual(self.cli("done", rid, "--json"), ("exit", 1))   # done once

    def test_list_shows_open_ones_first(self):
        rid = self.fired("Came")
        self.run_cmd(remind.cmd_add, when="30", message=["Waits"])
        listed = self.cli("list", "--json")["reminders"]
        self.assertEqual([(r["message"], r["state"], r["when"]) for r in listed],
                         [("Came", "open", "open"), ("Waits", "waiting", "time")])
        self.assertEqual(listed[0]["id"], rid)
        self.assertIsNone(listed[0]["at_unix"])
        self.assertTrue(any("open since" in line and "Came" in line for line in self.cli("list")))

    def test_closed_is_not_done(self):
        rid = self.fired()
        r = self.cli("closed", rid, "--json")
        self.assertIsNotNone(r["closed"])
        self.assertEqual([x["id"] for x in self.cli("open", "--json")["reminders"]], [rid])
        self.assertEqual(self.cli("closed", "nope", "--json"), ("exit", 1))

    def test_later_waits_again_with_its_id(self):
        rid = self.fired()
        self.armed.clear()
        r = self.cli("later", rid, "15", "--json")
        self.assertEqual((r["id"], r["state"], r["message"]), (rid, "waiting", "Receipts to Fennoa"))
        self.assertAlmostEqual(r["at_unix"], time.time() + 900, delta=5)
        self.assertEqual(self.armed, [rid])
        self.assertEqual(self.cli("open", "--json"), {"reminders": []})
        self.assertEqual([(x["id"], x["message"]) for x in self.rows()], [(rid, "Receipts to Fennoa")])
        self.run_cmd(remind.cmd_fire, id=rid)       # what fired it before (a comeback at the unlock) leaves it alone
        self.assertEqual(self.cli("open", "--json"), {"reminders": []})
        with remind.state() as rows:
            rows[0]["at"] = int(time.time())
        self.run_cmd(remind.cmd_fire, id=rid)                         # its time comes: open again, the same id
        self.assertEqual([x["id"] for x in self.cli("open", "--json")["reminders"]], [rid])
        self.assertEqual(self.cli("later", rid, "soon"), ("exit", 2))   # 15, 60 or tomorrow only

    def test_later_tomorrow_is_nine(self):
        import datetime
        now = datetime.datetime(2026, 12, 3, 22, 30).timestamp()
        self.assertEqual(datetime.datetime.fromtimestamp(remind.remind_open.later_at("tomorrow", now)),
                         datetime.datetime(2026, 12, 4, 9, 0))
        self.assertEqual(remind.remind_open.later_at("60", now), now + 3600)
        self.assertIsNone(remind.remind_open.later_at("2", now))

    def test_later_without_a_timer_stays_open(self):
        rid = self.fired()
        remind.arm = lambda r: (False, "no systemd")
        self.assertEqual(self.cli("later", rid, "60", "--json"), ("exit", 1))
        self.assertEqual([x["id"] for x in self.cli("open", "--json")["reminders"]], [rid])
        self.assertEqual(self.rows(), [])

    def test_reopen_undoes_done(self):
        rid = self.fired()
        self.cli("closed", rid)
        self.cli("done", rid)
        r = self.cli("reopen", rid, "--json")
        self.assertEqual((r["id"], r["state"]), (rid, "open"))
        self.assertIsNotNone(r["closed"])                              # as it was
        self.assertEqual(self.cli("reopen", rid, "--json"), ("exit", 1))

    def test_the_hubs_files_never_stop_the_banner(self):
        """remind_hub.told reads what others sync: whatever it raises, the reminder is told"""
        rung = []
        row = {"id": "abc", "at": 5, "message": "Bins out"}
        hub = types.SimpleNamespace(told=mock.Mock(side_effect=RecursionError("too deep")))
        with mock.patch.dict(sys.modules, remind_hub=hub), mock.patch.object(remind.remind_open, "ring", lambda r, *a: rung.append(r["id"])), \
                mock.patch.object(remind.remind_open.subprocess, "run"), mock.patch.object(sys, "stderr"):
            remind.remind_open.tell("abc", "Bins out", "", row=row)
        self.assertEqual(rung, ["abc"])

    def test_half_a_letter_from_the_hub_never_stops_the_banner(self):
        """A lone surrogate is fine in JSON and can't be a command's argument"""
        rung, row = [], {"id": "abc", "at": 5, "message": "Bins out"}
        hub = types.SimpleNamespace(told=lambda r: {"told_by": "hub", "told_to": ["\ud800"]})
        with mock.patch.dict(sys.modules, remind_hub=hub), mock.patch.object(remind.remind_open, "ring", lambda r, *a: rung.append(r["id"])), \
                mock.patch.dict(os.environ, NIGHTDRIVE_SIGNALS="/bin/true"):
            remind.remind_open.tell("abc", "Bins out", "", row=row)
        self.assertEqual(rung, ["abc"])

    def test_tell_without_quickshell_still_kept(self):
        """No banner (Quickshell down): a pinned notification, and it is open all the same."""
        self.banner_up = False
        self.assertEqual(self.cli("tell", "abc", "Bins out", "Thursday"), [])
        self.assertEqual(self.notified, [("Bins out", "Thursday")])
        self.assertEqual([(x["id"], x["note"]) for x in self.cli("open", "--json")["reminders"]], [("abc", "Thursday")])
        self.assertEqual(self.cli("tell", "../x", "Bad id"), ("exit", 2))

    def test_told_again_replaces_its_row(self):
        self.cli("tell", "rule-bins", "Bins out")
        self.cli("closed", "rule-bins")
        self.cli("tell", "rule-bins", "Bins out", "a week later")
        opened = self.cli("open", "--json")["reminders"]
        self.assertEqual([(x["id"], x["note"], x["closed"]) for x in opened], [("rule-bins", "a week later", None)])

    def restore(self):
        self.run_cmd(remind.cmd_restore)

    def open_row(self):
        return self.cli("open", "--json")["reminders"][0]

    def test_closed_comes_back_in_an_hour_then_at_login_then_never(self):
        """#4270: closed undone, it rings once in an hour (a time row with its id), closed again once at the next
        login, and after that only the list has it."""
        rid = self.fired()
        came = self.open_row()["came_unix"]
        self.armed.clear()
        r = self.cli("closed", rid, "--json")
        self.assertIsNotNone(r["closed"])
        self.assertEqual([(x["id"], x["message"], x["again"]) for x in self.rows()], [(rid, "Receipts to Fennoa", True)])
        self.assertAlmostEqual(self.rows()[0]["at"], time.time() + 3600, delta=5)
        self.assertEqual(self.armed, [rid])
        self.assertEqual(r["back"], remind.timers.iso(self.rows()[0]["at"]))
        self.assertEqual([x["state"] for x in self.cli("list", "--json")["reminders"]], ["open"])   # not twice
        self.assertTrue(any("back at" in line for line in self.cli("list")))
        self.cli("closed", rid)                                       # closed twice: still the one hour
        self.assertEqual(len(self.rows()), 1)
        self.run_cmd(remind.cmd_fire, id=rid)                         # the hour came
        self.assertEqual(self.rang, [(rid, "Receipts to Fennoa", "")] * 2)
        r = self.open_row()
        self.assertEqual((r["closed"], r["back"], r["came_unix"]), (None, None, came))   # the same open one
        self.assertEqual(self.rows(), [])
        self.armed.clear()
        self.assertEqual(self.cli("closed", rid, "--json")["back"], "login")
        self.assertEqual((self.armed, self.rows()), ([], []))         # no timer: the login brings it
        self.restore()
        self.assertEqual(len(self.rang), 3)
        self.assertEqual(self.open_row()["back"], None)
        self.restore()                                                # a second login: no more banners
        self.assertEqual(self.cli("closed", rid, "--json")["back"], None)
        self.restore()
        self.assertEqual((len(self.rang), self.armed, self.rows()), (3, [], []))
        self.assertEqual([x["id"] for x in self.cli("open", "--json")["reminders"]], [rid])   # only the list

    def test_logout_before_the_hour(self):
        """The session ends with the hour's timer: the next login arms it again, or tells it once its hour passed."""
        rid = self.fired()
        self.cli("closed", rid)
        self.armed.clear()
        self.restore()                                                # back within the hour: armed again
        self.assertEqual((self.armed, len(self.rang)), ([rid], 1))
        with remind.state() as rows:                                  # away past it
            rows[0]["at"] = int(time.time()) - 60
        self.restore()
        self.assertEqual(self.rang[1:], [(rid, "Receipts to Fennoa", "")])   # its own note, not "Missed …"
        self.assertEqual((self.rows(), self.open_row()["back"]), ([], None))
        self.assertEqual(self.cli("closed", rid, "--json")["back"], "login")   # the login still to come
        self.restore()
        self.assertEqual(len(self.rang), 3)

    def test_logout_while_waiting_for_login(self):
        rid = self.fired()
        self.cli("closed", rid)
        self.run_cmd(remind.cmd_fire, id=rid)
        self.cli("closed", rid)
        self.cli("closed", rid)                                       # closed twice: one login
        self.restore()
        self.restore()
        self.assertEqual(len(self.rang), 3)

    def test_done_takes_its_comeback_away(self):
        rid = self.fired()
        self.cli("closed", rid)
        self.cli("done", rid)
        self.assertEqual((self.rows(), self.disarmed), ([], [rid]))
        r = self.cli("reopen", rid, "--json")                         # undone: the login is left
        self.assertEqual(r["back"], "login")
        self.restore()
        self.assertEqual(len(self.rang), 2)

    def test_comeback_under_the_lock_waits_for_the_unlock(self):
        rid = self.fired()
        self.cli("closed", rid)
        remind.screen_locked = lambda: True
        seen = []
        remind.wait_for_unlock = lambda: (seen.append(len(self.rang)), True)[1]
        self.run_cmd(remind.cmd_fire, id=rid)
        self.assertEqual((seen, len(self.rang)), ([1], 2))

    def test_comeback_without_a_timer_waits_for_login(self):
        rid = self.fired()
        remind.arm = lambda r: (False, "no systemd")
        self.assertEqual(self.cli("closed", rid, "--json")["back"], "login")
        self.restore()
        self.assertEqual(len(self.rang), 2)
        self.assertEqual(self.cli("closed", rid, "--json")["back"], None)   # that was its last

    def test_rules_next_firing_drops_the_stale_comeback(self):
        self.cli("tell", "rule-bins", "Bins out")
        self.cli("closed", "rule-bins")
        self.cli("tell", "rule-bins", "Bins out", "Week 50")          # a week later, before the hour (edge)
        self.run_cmd(remind.cmd_fire, id="rule-bins")                 # the old hour: nothing more
        self.assertEqual(len(self.rang), 2)
        self.assertEqual(self.open_row()["back"], None)

    def test_cancel_all_leaves_open_ones(self):
        rid = self.fired()
        self.run_cmd(remind.cmd_cancel, id="all")
        self.assertEqual([x["id"] for x in self.cli("open", "--json")["reminders"]], [rid])


if __name__ == "__main__":
    unittest.main(verbosity=1, argv=sys.argv[:1])
