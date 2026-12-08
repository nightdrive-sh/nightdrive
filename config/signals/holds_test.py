#!/usr/bin/env python3
"""Requests a rule holds (holds.py, Dashboard #3753): held with a card, go or cancel from it, go after HOLD_MAX or
when the card isn't up, instead cancels, a gone caller ends its hold; the lid's and idle's sleeps get the hold as a
reminder after waking. Then the whole path over a bus of the tests' own, with nightdrive power --dry-run."""
import json, os, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import holds  # noqa: E402
import rules_match  # noqa: E402
from testbus import Bus  # noqa: E402

POWER = os.path.realpath(os.path.join(HERE, "../hypr/scripts/power"))


def rule(rid, on="sleep.request", **kw):
    r = {"id": rid, "on": on, "do": [{"type": "hold", "text": f"text of {rid}"}]}
    r.update(kw)
    return r


def request(topic="sleep.request", by="button", rid="q1"):
    return {"v": 1, "t": topic, "kind": "request", "id": rid, "ts": time.time(), "src": "test", "data": {"by": by}}


class FakeEngine:
    def __init__(self, rules):
        self.index = rules_match.Index(rules)
        self.spent, self.started = set(), []
        self.current = lambda t, k="": None

    def spend(self, r):
        self.spent.add(r["id"])

    def start(self, r, msg, why):
        self.started.append((r, why))


class HoldsTest(unittest.TestCase):
    def setUp(self):
        self.signals, self.replies, self.card = [], [], True
        self.engine = FakeEngine([])
        self.h = holds.Holds(self.engine, self.signals.append, lambda c, o: self.replies.append((c, o)),
                             lambda: self.card, lambda text: None)

    def topics(self):
        return [s["t"] for s in self.signals]

    def test_nothing_fired_goes(self):
        self.assertEqual(self.h.decide(request(), [], "c"), ("go", {}))
        self.assertEqual(self.signals, [])

    def test_held_then_card_cancels(self):
        answer, extra = self.h.decide(request(), [rule("a", label="Phone")], "c", mono=0)
        self.assertEqual((answer, extra["text"], extra["labels"]), ("held", "text of a", ["Phone"]))
        self.assertEqual(self.signals[0]["data"]["text"], "text of a")
        self.assertIsNone(self.h.decide_op("q1", "cancel"))
        self.assertEqual(self.replies, [("c", {"answer": "cancel", "id": "q1", "by": "card"})])
        self.assertEqual(self.topics(), ["request.held", "request.decided"])
        self.assertEqual(self.h.decide_op("q1", "go"), "no held request 'q1' (it went already, or never was)")

    def test_two_holds_one_card(self):
        _, extra = self.h.decide(request(), [rule("a"), rule("b")], "c", mono=0)
        self.assertEqual(extra["text"], "text of a\ntext of b")

    def test_hold_max_goes(self):
        self.h.decide(request(), [rule("a")], "c", mono=0)
        self.h.tick(mono=holds.HOLD_MAX - 1)
        self.assertEqual(self.replies, [])
        self.h.tick(mono=holds.HOLD_MAX)
        self.assertEqual(self.replies, [("c", {"answer": "go", "id": "q1", "by": "time"})])
        self.assertEqual(self.signals[-1]["data"]["by"], "time")

    def test_no_card_goes_with_a_reminder(self):
        self.card = False
        self.assertEqual(self.h.decide(request(), [rule("a")], "c"), ("go", {"unheld": "no card"}))
        (r, why), = self.engine.started
        self.assertEqual((r["do"][0]["type"], r["do"][0]["text"], why), ("remind", "text of a", "reminded"))

    def test_instead_cancels(self):
        answer, extra = self.h.decide(request(), [rule("a"), {"id": "b", "on": "sleep.request", "instead": True,
                                                              "do": [{"type": "notify", "title": "x"}]}], "c")
        self.assertEqual((answer, extra["rule"]), ("cancel", "b"))
        self.assertEqual(self.signals[-1]["data"]["answer"], "cancel")

    def test_gone_caller_ends_its_hold(self):
        self.h.decide(request(), [rule("a")], "c", mono=0)
        self.h.gone("other")
        self.assertEqual(len(self.h.held), 1)
        self.h.gone("c")
        self.assertEqual((self.h.held, self.signals[-1]["data"]["by"]), ({}, "gone"))

    def test_lid_sleep_reminds_after_waking(self):
        self.engine = FakeEngine([rule("a", once=True), rule("b", **{"if": [
            {"field": "by", "op": "eq", "value": "key"}]})])
        self.h.engine = self.engine
        self.h.on_signal({"t": "sleep.before", "id": "s", "ts": 0, "data": {"why": "lid"}})
        self.assertEqual((self.engine.started, self.engine.spent), ([], {"a"}))   # b asks for a key: not the lid
        self.h.on_signal({"t": "wake", "id": "w", "ts": 0, "data": {}})
        (r, why), = self.engine.started
        self.assertEqual((r["id"], r["do"][0]["text"], why), ("a", "text of a", "reminded"))
        self.h.on_signal({"t": "wake", "id": "w2", "ts": 0, "data": {}})
        self.assertEqual(len(self.engine.started), 1)                              # once only

    def test_asked_sleep_doesnt_remind_again(self):
        self.engine = FakeEngine([rule("a")])
        self.h.engine = self.engine
        self.h.decide(request(), [], "c")           # the Sleep button's request went
        self.h.on_signal({"t": "sleep.before", "id": "s", "ts": 0, "data": {"why": "other"}})
        self.h.on_signal({"t": "wake", "id": "w", "ts": 0, "data": {}})
        self.assertEqual(self.engine.started, [])


class PowerOverTheBusTest(unittest.TestCase):
    """nightdrive power --dry-run against a bus of the tests' own: what the Sleep button runs, without sleeping."""

    def setUp(self):
        self.bus = Bus().start()

    def tearDown(self):
        self.bus.stop()

    def power(self, *args):
        return subprocess.Popen([POWER, *args, "--dry-run", "--json"], env=self.bus.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def answer(self, p):
        out, _ = p.communicate(timeout=10)
        return json.loads(out.splitlines()[0]), p.returncode

    def test_no_rule_goes(self):
        self.assertEqual(self.answer(self.power("sleep")), (
            {"action": "sleep", "answer": "go", "why": "nothing held it", "dry_run": True}, 0))

    def test_a_program_holds_the_computer_awake(self):
        """keep-awake's hold (#4570): told as a signal, not asked of the rules, and only while its lease and unit are there."""
        folder = os.path.join(self.bus.env["XDG_RUNTIME_DIR"], "nightdrive/keep-awake.d")
        os.makedirs(folder)
        with tempfile.TemporaryDirectory() as tmp:
            active = os.path.join(tmp, "active")
            # Also what would put the computer to sleep, as this one goes without --dry-run
            with open(os.path.join(tmp, "systemctl"), "w") as f:
                f.write('#!/bin/sh\n[ "$4" = nightdrive-keep-awake-hold-forge.service ] && [ -e %s ]\n' % active)
            os.chmod(os.path.join(tmp, "systemctl"), 0o755)
            self.bus.env = {**self.bus.env, "PATH": tmp + ":" + os.environ["PATH"]}

            def hold(until):
                with open(os.path.join(folder, "forge"), "w") as f:
                    f.write("%d\nForge prints Pipe hook\n" % until)
            hold(time.time() + 600)
            self.assertEqual(self.answer(self.power("sleep"))[0]["answer"], "go")       # its unit was killed
            with open(active, "w"):
                pass
            got, code = self.answer(self.power("sleep"))
            self.assertEqual((got["answer"], got["why"], code), ("cancel", "Keep Awake is on while Forge prints Pipe hook", 1))
            self.assertEqual(self.answer(self.power("lock"))[0]["answer"], "go")
            s, f = self.bus.watcher(["sleep.*"])
            with s, f:
                s.settimeout(10)
                r = subprocess.run([POWER, "sleep", "--by", "button"], env=self.bus.env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stderr)
                m = json.loads(f.readline())
            self.assertEqual((m["t"], m["data"]), ("sleep.held", {"why": "Forge prints Pipe hook", "by": "button"}))
            hold(time.time() - 1)
            self.assertEqual(self.answer(self.power("sleep"))[0]["answer"], "go")

    def test_no_bus_goes(self):
        self.bus.stop()
        self.assertEqual(self.answer(self.power("shutdown"))[0]["why"], "no bus")

    def test_held_by_a_rule_then_the_card(self):
        self.bus.write_rules([rule("a", on="lock.request", **{"if": [{"field": "by", "op": "eq", "value": "key"}]})])
        self.assertEqual(self.answer(self.power("lock", "--by", "button"))[0]["answer"], "go")   # not by key
        s, card = self.bus.stream()
        self.bus.send(card, {"op": "watch", "patterns": ["request.*"], "shows": ["hold"]})
        self.bus.send(card, {"op": "held"})
        self.assertEqual(json.loads(card.readline())["held"], [])
        p = self.power("lock", "--by", "key")
        held = json.loads(card.readline())
        self.assertEqual((held["t"], held["data"]["text"], held["data"]["by"]), ("request.held", "text of a", "key"))
        self.bus.send(card, {"op": "decide", "id": held["data"]["id"], "answer": "go"})
        self.assertEqual(json.loads(card.readline())["t"], "request.decided")
        self.assertEqual(json.loads(card.readline()), {"ok": True})
        self.assertEqual(self.answer(p), ({"action": "lock", "answer": "go", "why": "held, then go",
                                           "dry_run": True}, 0))
        s.close()

    def test_instead_cancels(self):
        self.bus.write_rules([{"id": "b", "on": "shutdown.request", "instead": True,
                               "do": [{"type": "notify", "title": "Not now"}]}])
        self.assertEqual(self.answer(self.power("shutdown")), (
            {"action": "shutdown", "answer": "cancel", "why": "a rule does something else instead",
             "dry_run": True}, 1))


if __name__ == "__main__":
    unittest.main()
