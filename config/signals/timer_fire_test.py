#!/usr/bin/env python3
"""A schedule or remind row's timer (#3762): `python3 config/signals/timer_fire_test.py`. On a bus of the tests' own
(testbus.py): timer.fired runs the row's rule once, also under the lock (marked, then at the unlock); with no bus, or a
bus that takes nothing, the timer runs it itself; and however many start it, it acts once. The row's action here
appends to a file instead of a banner or a command: nothing reaches the desktop the tests run on."""
import json, os, socket, sys, tempfile, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from testbus import Bus  # noqa: E402
import actions  # noqa: E402
import rules_rows  # noqa: E402
import timer_fire  # noqa: E402


class Fire(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        self.lock = os.path.join(self.bus.root, "locked")
        self.out = os.path.join(self.bus.root, "fired")
        self.bus.env.update(NIGHTDRIVE_RULES_LOCK=self.lock, NIGHTDRIVE_RULES_POLL="0.1")
        # This process runs the rule itself when no bus does: the same home, lock and poll
        p = mock.patch.dict(os.environ, {k: self.bus.env[k] for k in ("HOME", "XDG_RUNTIME_DIR",
                                                                       "NIGHTDRIVE_RULES_LOCK", "NIGHTDRIVE_RULES_NOTIFY")})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.bus.stop)
        q = mock.patch.object(actions, "UNLOCK_POLL", 0.1)
        q.start()
        self.addCleanup(q.stop)

    def row(self, rid="aa"):
        """A remind row's rule, its banner swapped for a line in self.out."""
        rule = rules_rows.as_rule("remind", {"id": rid, "at": int(time.time()) - 1, "message": "Tea"})
        rule["do"] = [{"type": "run", "argv": ["sh", "-c", f"echo {rid} >> {self.out}"]}]
        return rule

    def write(self, *rules):
        os.makedirs(os.path.dirname(self.bus.rules_file()), exist_ok=True)
        with open(self.bus.rules_file(), "w") as f:
            json.dump({"rules": list(rules)}, f)

    def fired(self, wait=5.0):
        """The lines the action wrote, once one came (or after wait)."""
        end = time.monotonic() + wait
        while time.monotonic() < end and not os.path.exists(self.out):
            time.sleep(0.05)
        time.sleep(0.3)        # a second firing, were there one, would have come by now
        try:
            with open(self.out) as f:
                return f.read().split()
        except FileNotFoundError:
            return []

    def test_the_bus_runs_it_once(self):
        self.bus.start()
        self.write(self.row())
        self.assertEqual(self.bus.ask({"op": "reload"}), {"ok": True})
        self.assertEqual(timer_fire.fire("remind", "aa")["by"], "bus")
        self.assertEqual(self.fired(), ["aa"])
        self.assertIsNone(rules_rows.find("remind", "aa"))
        self.assertEqual(timer_fire.fire("remind", "aa")["by"], "nobody")   # a second timer: nothing
        self.assertEqual(self.fired(1), ["aa"])

    def test_under_the_lock_marked_then_run_at_the_unlock(self):
        self.bus.start()
        self.write(self.row())
        self.bus.ask({"op": "reload"})
        open(self.lock, "w").close()
        self.assertEqual(timer_fire.fire("remind", "aa")["by"], "bus")
        self.assertEqual(rules_rows.find("remind", "aa")["row"]["state"], "unlock")
        self.assertEqual(self.fired(0.5), [])
        os.remove(self.lock)
        self.assertEqual(self.fired(), ["aa"])

    def test_no_bus_the_timer_runs_it(self):
        self.write(self.row())
        out = timer_fire.fire("remind", "aa")
        self.assertEqual((out["sent"], out["by"]), (False, "here"))
        self.assertEqual(self.fired(), ["aa"])
        self.assertIsNone(rules_rows.find("remind", "aa"))

    def test_a_bus_that_takes_nothing(self):
        """The socket is there but nothing reads it (a hung bus): after the wait the timer runs it itself."""
        os.makedirs(self.bus.dir, exist_ok=True)
        deaf = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        deaf.bind(os.path.join(self.bus.dir, "emit.sock"))
        self.addCleanup(deaf.close)
        self.write(self.row())
        out = timer_fire.fire("remind", "aa", wait=0.5)
        self.assertEqual((out["sent"], out["by"]), (True, "here"))
        self.assertEqual(self.fired(), ["aa"])

    def test_many_starts_act_once(self):
        """The bus, two timers and a restore's claim at once: one line."""
        self.bus.start()
        self.write(self.row())
        self.bus.ask({"op": "reload"})
        threads = [threading.Thread(target=timer_fire.fire, args=("remind", "aa"), kwargs={"wait": 0})
                   for _ in range(3)]
        threads.append(threading.Thread(target=rules_rows.claim, args=("remind", "aa")))
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertLessEqual(len(self.fired(2)), 1)

    def test_cancelled_never_runs(self):
        self.write(self.row(), self.row("bb"))
        rules_rows.claim("remind", "aa")              # remind cancel takes the row out the same way
        self.assertEqual(timer_fire.fire("remind", "aa")["by"], "nobody")
        self.assertEqual(self.fired(0.5), [])


class Rows(unittest.TestCase):
    """rules_rows on its own: a row's rule, a claim, the old file moved in."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.p = os.path.join(self.dir.name, "rules.json")

    def test_rules_from_rows(self):
        r = rules_rows.as_rule("schedule", {"id": "s1", "on": "arrive", "place": "work", "from": 1800000000,
                                            "added": 1700000000, "command": "make", "kind": "claude"})
        self.assertEqual((r["on"], r["label"], r["once"], r["created"]), ("place.arrive", "Ask Claude: make", True,
                                                                         1700000000))
        self.assertEqual(r["if"], [{"field": "place", "op": "eq", "value": "work"},
                                   {"field": "@ts", "op": "ge", "value": 1800000000}])
        import rules_store
        self.assertEqual(rules_store.problems(r), [])
        self.assertTrue(rules_store.problems({**r, "app": "deck"}))

    def test_claim_once(self):
        with rules_rows.locked("remind", self.p) as rows:
            rows.append({"id": "aa", "at": 2000000000, "message": "x"})
        self.assertEqual(rules_rows.claim("remind", "aa", self.p)["message"], "x")
        self.assertIsNone(rules_rows.claim("remind", "aa", self.p))
        self.assertFalse(rules_rows.mark("remind", "aa", self.p, state="unlock"))

    def test_other_rules_kept(self):
        with open(self.p, "w") as f:
            json.dump({"rules": [{"id": "r1", "on": "unlock", "do": [{"type": "notify", "title": "Hi"}]}]}, f)
        with rules_rows.locked("schedule", self.p) as rows:
            rows.append({"id": "s1", "on": "login", "added": 1, "command": "make"})
        with open(self.p) as f:
            self.assertEqual([r["id"] for r in json.load(f)["rules"]], ["r1", "schedule-s1"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
