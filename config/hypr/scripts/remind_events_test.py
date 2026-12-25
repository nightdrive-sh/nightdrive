#!/usr/bin/env python3
"""remind's events (#3279, #3762): `python3 config/hypr/scripts/remind_events_test.py`. wake, login, arrive PLACE and
leave PLACE as WHEN, --from, each reminder a rule the bus's signals fire (rules_match and the rule runner, as the broker
runs them), one that comes under the lock waiting for the unlock, a week not seen told anyway ("Didn't arrive at
work"), and each told once whoever comes first (a login's restore and the bus's runners, side by side). places.json and
the rules are in a throwaway home; systemd, the lock and the banner are stubbed: nothing here starts a timer or shows
anything."""

import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("remind", os.path.join(HERE, "remind"))
remind = importlib.util.module_from_spec(importlib.util.spec_from_loader("remind", loader))
loader.exec_module(remind)
import actions  # noqa: E402  config/signals, on the path remind put it on
import rules_match  # noqa: E402
import rules_store  # noqa: E402

REAL_TELL = remind.tell       # Stubbed patches it; held() runs the real one, down to the banner
REAL_REMIND = actions.remind   # Stubbed patches it; Open runs the real one, which keeps the reminder open (#4268)
DAY = 86400


class Stubbed(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.locked = False
        self.armed, self.disarmed, self.told, self.active = [], [], [], set()
        home = os.path.join(self.dir.name, "home")
        os.makedirs(os.path.join(home, ".config", "nightdrive"))
        with open(os.path.join(home, ".config", "nightdrive", "places.json"), "w") as f:
            json.dump({"places": [{"name": "work", "wifi": ["Office"]}, {"name": "home", "wifi": ["Den"]}]}, f)
        self.wait = lambda: True               # the runner's wait for the unlock: it came
        patches = [mock.patch.dict(os.environ, {"HOME": home}),
                   mock.patch.object(actions, "screen_locked", lambda: self.locked),
                   mock.patch.object(actions, "wait_for_unlock", lambda: self.wait()),
                   mock.patch.object(actions, "remind", lambda a, rule, cause=None: self.told.append((a["text"], a["note"]))),
                   mock.patch.object(remind.remind_open, "banner",
                                     lambda rid, m, n, tries=1: (self.told.append((m, n)), True)[1]),
                   mock.patch.object(remind.remind_open, "came", lambda *a, **k: None),
                   mock.patch.object(remind.timers, "disarm", lambda unit: self.disarmed.append(unit))]
        for name, stub in [("STATE", os.path.join(self.dir.name, "reminders.json")),
                           ("CANCELLED", os.path.join(self.dir.name, "reminders-cancelled.json")),
                           ("arm", lambda r: (self.armed.append(r["id"]), (True, ""))[1]),
                           ("disarm", self.disarmed.append),
                           ("armed", lambda rid: rid in self.active),
                           ("screen_locked", lambda: self.locked),
                           ("wait_for_unlock", lambda: self.wait()),
                           ("tell", lambda rid, message, note, tries=1, again=False, signal=None, row=None: self.told.append((message, note)))]:
            patches.append(mock.patch.object(remind, name, stub))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def call(self, name, **kw):
        with mock.patch("builtins.print") as out:
            getattr(remind, "cmd_" + name)(types.SimpleNamespace(**kw))
        return json.loads(out.call_args[0][0]) if kw.get("json") and out.call_args else None

    def add(self, when, message, start=None):
        return self.call("add", json=True, when=when, message=[message], from_=start)

    def rows(self):
        with remind.state() as rows:
            return list(rows)

    def signal(self, topic, **data):
        """The bus as the broker runs it: the rules this signal fires (rules_match), each by the rule runner. → ids."""
        msg = {"t": topic, "kind": "event", "id": "s1", "ts": time.time(), "src": "test", "data": data}
        fired = rules_match.Index(rules_store.read()).fired(msg, lambda topic, key="": None)
        for r in fired:
            actions.run_job(r, msg)
        return [r["id"] for r in fired]

    def state_now(self):
        return [r["state"] for r in self.call("list", json=True)["reminders"]]

    def put(self, *rows):
        with open(remind.STATE, "w") as f:
            json.dump({"reminders": list(rows)}, f)

    def messages(self):
        return [t[0] for t in self.told]


class PhoneArrives(Stubbed):
    def test_home_by_the_phone_with_the_computer_there_all_along(self):
        """Jari's own (#5790): out on an errand, the computer left on at home, on its Wi-Fi the whole time."""
        import place_check
        import place_report
        now = int(time.time())
        home = os.environ["HOME"]
        with open(os.path.join(home, ".config", "nightdrive", "places.json"), "w") as f:
            json.dump({"places": [{"name": "home", "wifi": ["Den"],
                                   "centre": {"lat": 60.17, "lon": 24.94, "radius": 150}}]}, f)
        send = lambda topic, data, kind="event", ts=None: kind == "event" and self.signal(topic, **data)
        wifi = lambda at: place_check.check(now=at, wifi=["Den"], arm=lambda at: None, disarm=lambda u: None,
                                            bus=lambda *a: place_check.tell_bus(*a, send=send, started=0))
        phone = lambda event, at: place_report.event({"device": "p1", "place": "home", "event": event, "made": at},
                                                     at, send)
        wifi(now - 7200)
        place_report.watch({"device": "p1", "places": [{"place": "home", "here": True}]}, now - 7200, send)
        self.add("arrive home", "Dishwasher on, ham in the oven")
        phone("leave", now - 3000)
        wifi(now - 1500)
        self.assertEqual(self.told, [])
        phone("arrive", now)
        self.assertEqual(self.told, [("Dishwasher on, ham in the oven", "On arriving at home")])

    def test_an_arrival_told_late_isnt_a_later_reminders(self):
        """The phone reached nobody as it came home; its word comes hours later, after "when I come home" was said."""
        self.add("arrive home", "Take the bins in")
        msg = {"t": "place.arrive", "kind": "event", "id": "s1", "ts": time.time() - 3 * 3600, "src": "test",
               "data": {"place": "home", "by": "phone"}}
        fires = lambda m: [r["id"] for r in rules_match.Index(rules_store.read()).fired(m, lambda topic, key="": None)]
        self.assertEqual(fires(msg), [])
        self.assertEqual(len(fires({**msg, "ts": time.time()})), 1)


class Add(Stubbed):
    def test_events_as_when(self):
        for when, kind, place in [("wake", "wake", None), ("login", "login", None),
                                  ("arrive WORK", "arrive", "work"), ("leave home", "leave", "home")]:
            out = self.add(when, "Tea")
            self.assertEqual((out["when"], out["place"], out["at"], out["clock"]), (kind, place, None, None), when)
            self.assertEqual(out["label"], kind + (" " + place if place else ""))
        # only an arrival and a leaving have a timer: their week
        ids = {r["on"]: r["id"] for r in self.rows()}
        self.assertEqual(self.armed, [ids["arrive"], ids["leave"]])

    def test_unknown_place_and_from_without_event_refused(self):
        for when, start in [("arrive office", None), ("arrive", None), ("wake work", None), ("15", "05:00"),
                            ("arrive work", "yesterday")]:
            with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                self.add(when, "x", start)
        self.assertEqual(self.rows(), [])

    def test_from_keeps_an_early_arrival(self):
        out = self.add("arrive work", "Write the dialogue", "05:00")
        self.assertIsNotNone(out["from"])
        start = self.rows()[0]["from"]
        with mock.patch("time.time", return_value=start - 60):
            self.assertEqual(self.signal("place.arrive", place="work"), [])
        self.assertEqual(self.told, [])
        with mock.patch("time.time", return_value=start + 60):
            self.assertEqual(len(self.signal("place.arrive", place="Work")), 1)
        self.assertEqual(self.messages(), ["Write the dialogue"])
        self.assertEqual(self.told[0][1], "On arriving at work")
        self.assertEqual(self.rows(), [])

    def test_unquoted_place(self):
        self.assertEqual(remind.join_place(["add", "arrive", "work", "Tea"]), ["add", "arrive work", "Tea"])
        self.assertEqual(remind.join_place(["add", "--from", "05:00", "leave", "home", "Go"]),
                         ["add", "--from", "05:00", "leave home", "Go"])
        self.assertEqual(remind.join_place(["add", "15", "arrive", "soon"]), ["add", "15", "arrive", "soon"])

    def test_command_line(self):
        """As typed: --json before WHEN, the place unquoted, --from anywhere. wake has no timer: nothing is armed."""
        import subprocess
        run = lambda *args: subprocess.run([os.path.join(HERE, "remind"), *args], capture_output=True, text=True,
                                           env={**os.environ, "XDG_RUNTIME_DIR": self.dir.name})
        out = json.loads(run("--json", "wake", "Stretch", "--from", "05:00").stdout)
        self.assertEqual((out["when"], out["message"]), ("wake", "Stretch"))
        self.assertEqual(json.loads(run("--json").stdout)["reminders"][0]["id"], out["id"])
        self.assertIn("No location called 'office'", run("arrive", "office", "x").stderr)

    def test_list_times_first_then_events(self):
        self.add("arrive work", "B")
        self.add("wake", "A")
        self.add("30", "C")
        out = self.call("list", json=True)["reminders"]
        self.assertEqual([r["message"] for r in out], ["C", "A", "B"])
        self.assertEqual([r["when"] for r in out], ["time", "wake", "arrive"])
        self.assertEqual({r["state"] for r in out}, {"waiting"})


class Events(Stubbed):
    def test_arrival_tells_its_place_only_once(self):
        rid = self.add("arrive work", "Work")["id"]
        self.add("arrive home", "Home")
        self.add("leave work", "Left")
        self.signal("place.arrive", place="work")
        self.signal("place.arrive", place="work")
        self.assertEqual(self.messages(), ["Work"])
        self.assertEqual(sorted(r["message"] for r in self.rows()), ["Home", "Left"])
        self.assertEqual(self.disarmed, ["nightdrive-remind-" + rid])    # its week's timer: it came

    def test_under_the_lock_waits_for_the_unlock(self):
        self.add("leave work", "Buy milk")
        self.locked = True
        seen = []
        self.wait = lambda: (seen.append(self.state_now()), True)[1]
        self.signal("place.leave", place="work")
        self.assertEqual(seen, [["unlock"]])            # listed as waiting for the unlock while it does
        self.assertEqual(self.told, [("Buy milk", "On leaving work")])
        self.signal("place.leave", place="work")        # leaving again doesn't tell it twice
        self.assertEqual(len(self.told), 1)

    def test_two_runners_under_the_lock_tell_it_once(self):
        """A bus restart while one waits, and the signal again: two runners wait; the unlock tells it once."""
        self.add("wake", "Stretch")
        self.locked = True
        gate = threading.Event()
        self.wait = lambda: gate.wait(5)
        threads = [threading.Thread(target=self.signal, args=("wake",)) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(0.2)
        self.assertEqual(self.state_now(), ["unlock"])
        gate.set()
        for t in threads:
            t.join()
        self.assertEqual(self.told, [("Stretch", "On waking")])
        self.assertEqual(self.rows(), [])

    def test_session_ends_under_the_lock_next_login_tells_it(self):
        self.add("wake", "Stretch")
        self.locked = True
        self.wait = lambda: False                      # the lock stayed up past the runner's limit, or it was stopped
        self.signal("wake")
        self.assertEqual((self.told, self.state_now()), ([], ["unlock"]))
        self.locked = False
        self.call("restore")
        self.assertEqual(self.told, [("Stretch", "On waking")])

    def test_wake_with_no_lock_now(self):
        self.add("wake", "Stretch")
        self.signal("unlock")                          # an unlock is no wake
        self.assertEqual(self.told, [])
        self.signal("wake")
        self.assertEqual(self.messages(), ["Stretch"])

    def test_cancelled_while_it_waits_for_the_unlock(self):
        rid = self.add("wake", "Gone")["id"]
        self.locked = True
        self.wait = lambda: (self.call("cancel", json=True, id=rid), True)[1]
        self.signal("wake")
        self.assertEqual(self.told, [])

    def test_week_not_seen_comes_anyway(self):
        self.add("arrive work", "Characters")
        rid = self.rows()[0]["id"]
        self.call("expire", id=rid)                # not its week yet (a stray run): nothing
        self.assertEqual(self.told, [])
        with mock.patch("time.time", return_value=time.time() + 7 * DAY + 5):
            self.call("expire", id=rid)
        self.assertEqual(self.messages(), ["Characters"])
        self.assertEqual(self.told[0][1], "Didn't arrive at work in a week")
        self.assertEqual(self.rows(), [])

    def test_week_under_the_lock_waits_and_keeps_its_note(self):
        self.add("leave home", "Keys")
        rid = self.rows()[0]["id"]
        self.locked = True
        self.wait = lambda: False                      # the session ended before the unlock
        with mock.patch("time.time", return_value=time.time() + 7 * DAY + 5):
            self.call("expire", id=rid)
        self.assertEqual(self.told, [])
        self.assertEqual(self.state_now(), ["unlock"])
        self.locked = False
        with mock.patch("time.time", return_value=time.time() + 7 * DAY + 5):
            self.call("restore")
        self.assertTrue(self.told[0][1].startswith("Didn't leave home"), self.told)

    def test_cancel_takes_its_timer(self):
        self.add("arrive work", "x")
        rid = self.rows()[0]["id"]
        self.call("cancel", json=True, id=rid)
        self.assertEqual(self.disarmed, [rid])
        self.assertEqual(self.signal("place.arrive", place="work"), [])
        self.assertEqual(self.told, [])


class Login(Stubbed):
    def test_restore(self):
        now = int(time.time())
        self.put({"id": "t1", "at": now - 60, "message": "Missed time"},
                 {"id": "t2", "at": now + 600, "message": "Later"},
                 {"id": "l1", "on": "login", "added": now - 99, "message": "At login"},
                 {"id": "l2", "on": "login", "added": now - 99, "from": now + 3600, "message": "Not yet"},
                 {"id": "w1", "on": "wake", "added": now - 99, "message": "Wake"},
                 {"id": "a1", "on": "arrive", "place": "work", "added": now - 99, "message": "Arrive"},
                 {"id": "a2", "on": "arrive", "place": "work", "added": now - 8 * DAY, "message": "Old"},
                 {"id": "u1", "on": "leave", "place": "home", "added": now - 99, "state": "unlock", "message": "Under"})
        self.call("restore")
        self.assertEqual(sorted(self.messages()), ["At login", "Missed time", "Old", "Under"])
        self.assertEqual(sorted(r["id"] for r in self.rows()), ["a1", "l2", "t2", "w1"])
        self.assertEqual(sorted(self.armed), ["a1", "t2"])   # the timers the logout took
        notes = dict(self.told)
        self.assertTrue(notes["Old"].startswith("Didn't arrive at work"))
        self.assertTrue(notes["Missed time"].startswith("Missed while you were away"))

    def test_restore_and_the_bus_side_by_side(self):
        """A login brings both at once (autostart.lua's restore, the bus's login and place.arrive): an arrival and a
        login reminder are each told once."""
        self.add("arrive work", "Arrive")
        self.add("login", "Login")
        restore = lambda: remind.cmd_restore(types.SimpleNamespace())
        event = lambda: (self.signal("place.arrive", place="work"), self.signal("login"))
        with mock.patch("builtins.print"):   # once around the threads: a patch per thread would race
            for order in [(restore, event, restore), (event, restore, event)]:   # either order, and a double start
                threads = [threading.Thread(target=f) for f in order]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
        self.assertEqual(sorted(self.messages()), ["Arrive", "Login"])

    def overdue(self, *ids):
        now = int(time.time())
        with remind.state() as rows:
            rows.extend({"id": i, "at": now - 600 + n, "message": i} for n, i in enumerate(ids))

    def held(self, answers, up_after=2):
        """restore with the first banners held back (Quickshell still starting, up_after tries), the phone answering
        meanwhile. → the ids rung."""
        rang, tries = [], []

        def banner(rid, m, n, tries_=1, **k):
            tries.append(rid)
            if len(tries) == 1:
                answers()
            if len(tries) <= up_after:
                return False
            rang.append(rid)
            return True
        with mock.patch.object(remind.remind_open, "banner", banner), mock.patch.object(remind, "tell", REAL_TELL), \
                mock.patch.object(remind.time, "sleep", lambda s: None):
            self.call("restore")
        return rang

    def test_phone_answers_a_later_one_while_the_first_banner_waits(self):
        """#5753: several overdue at once, the first banner held back: each is open from the start, so the phone's Done
        and Later are answered, and what was answered isn't shown any more."""
        self.overdue("first", "done", "later", "last")
        out = {}

        def answers():
            out["open"] = [r["id"] for r in self.call("open", json=True)["reminders"]]
            out["done"] = self.call("done", json=True, id="done")["done"]["id"]
            out["later"] = self.call("later", json=True, id="later", choice="60")["id"]
        self.assertEqual(self.held(answers), ["first", "last"])
        self.assertEqual(sorted(out["open"]), ["done", "first", "last", "later"])
        self.assertEqual((out["done"], out["later"]), ("done", "later"))
        self.assertEqual([r["id"] for r in self.rows()], ["later"])
        self.assertEqual(sorted(r["id"] for r in self.call("open", json=True)["reminders"]), ["first", "last"])

    def test_first_one_done_or_closed_while_its_banner_waits(self):
        """Also the one whose own banner waits; and one closed on the banner Quickshell shows of the open ones as it
        starts (RemindToast.qml) doesn't ring after it."""
        self.overdue("first", "closed", "last")
        self.assertEqual(self.held(lambda: (self.call("done", json=True, id="first"),
                                            self.call("closed", json=True, id="closed"))), ["last"])

    def test_no_quickshell_a_notification_each(self):
        self.overdue("a", "b")
        sent = []
        with mock.patch.object(remind.remind_open, "notify", lambda m, n="", r=None: sent.append(m)):
            self.assertEqual(self.held(lambda: None, up_after=99), [])
        self.assertEqual(sent, ["a", "b"])


class Open(Stubbed):
    """The bus's reminders go through remind_open.tell too (#4268): a Remind row's under its own id, so Later brings it
    back as itself, and a rule's (rules --remind, a hold's text) as rule-ID, which its next firing replaces."""
    def setUp(self):
        super().setUp()
        self.rang = []
        for obj, name, stub in [(actions, "remind", REAL_REMIND),
                                (remind.remind_open, "banner",
                                 lambda rid, m, n, tries=1: (self.rang.append((rid, m, n)), True)[1])]:
            p = mock.patch.object(obj, name, stub)
            p.start()
            self.addCleanup(p.stop)

    def opened(self):
        return [(r["id"], r["message"], r["note"]) for r in self.call("open", json=True)["reminders"]]

    def test_row_told_on_the_bus_stays_open_and_later_brings_it_back(self):
        rid = self.add("wake", "Stretch")["id"]
        self.assertEqual(self.signal("wake"), ["remind-" + rid])
        self.assertEqual(self.rang, [(rid, "Stretch", "On waking")])
        self.assertEqual(self.opened(), [(rid, "Stretch", "On waking")])
        self.assertEqual(self.rows(), [])
        out = self.call("later", json=True, id=rid, choice="60")
        self.assertEqual((out["id"], out["when"], out["message"]), (rid, "time", "Stretch"))
        self.assertEqual(self.opened(), [])
        self.assertEqual(self.armed[-1], rid)
        with open(rules_store.path()) as f:   # the bus's rule again, for its timer
            self.assertIn("remind-" + rid, [r["id"] for r in json.load(f)["rules"]])

    def test_rule_firing_again_replaces_its_open_row(self):
        rule = {"id": "bins", "on": "clock", "label": "Bins: Thursday", "do": []}
        actions.remind({"type": "remind", "text": "Bins out"}, rule)
        self.call("closed", json=True, id="rule-bins")
        actions.remind({"type": "remind", "text": "Bins out", "note": "Week 50"}, rule)
        self.assertEqual(self.opened(), [("rule-bins", "Bins out", "Week 50")])
        self.assertIsNone(self.call("open", json=True)["reminders"][0]["closed"])
        self.assertEqual([r[2] for r in self.rang], ["Bins: Thursday", "Week 50"])

    def test_comeback_comes_over_the_bus(self):
        """#4270: closed, its hour's time row is a rule the timer's timer.fired brings, as the same open one."""
        rid = self.add("wake", "Stretch")["id"]
        self.signal("wake")
        self.call("closed", json=True, id=rid)
        self.assertEqual(self.signal("timer.fired", rule="remind-" + rid), ["remind-" + rid])
        self.assertEqual(self.rang, [(rid, "Stretch", "On waking")] * 2)   # its own note again
        self.assertEqual(self.opened(), [(rid, "Stretch", "On waking")])
        self.assertEqual(self.rows(), [])

    def test_without_quickshell_the_runners_notification(self):
        sent = []
        # came() emits remind.came through the same subprocess.run: only the runner's notification is counted here
        with mock.patch.object(remind.remind_open, "banner", lambda *a, **k: False), \
                mock.patch.object(remind.remind_open, "came", lambda *a, **k: None), \
                mock.patch.object(actions.subprocess, "run", lambda argv, **k: sent.append(argv)):
            actions.remind({"type": "remind", "text": "Charger"}, {"id": "h1", "on": "sleep.request"})
        self.assertEqual(len(sent), 1)
        self.assertIn("Charger", sent[0])
        self.assertEqual(self.opened(), [("rule-h1", "Charger", "")])


if __name__ == "__main__":
    unittest.main(verbosity=1, argv=sys.argv[:1])
