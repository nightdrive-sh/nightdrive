#!/usr/bin/env python3
"""The signal bus's budgets (Dashboard #3747 › Väylä, #3751): `python3 config/signals/signals_perf_test.py`.
The bus must never slow the desktop, so each of these is a test, run in CI like any other:

  emit as a process (hypr/scripts/signals emit)      ≤ 10 ms   a script that sends a signal and goes on
  a request as a process, nothing holding it        ≤ 20 ms   a button that asks before it acts
  nightdrive power sleep, nothing holding it        ≤ 20 ms   the Sleep button, before suspend (#3753)
  a signal against 200 patterns                     ≤ 1 ms    watchers' patterns
  a signal against 200 rules (if and while)         ≤ 1 ms    what the rules cost each signal (#3752)
  the broker passing one signal to 10 watchers      ≤ 1 ms

A process's time is mostly Python starting, and a busy machine (other builds, a CI runner) slows that start by more
than our whole budget. So each run of the command goes in turn with a run of a bare `python3 -IS -c pass`, and the
lower quartiles of both are taken (low() says why): where the bare start's is within BARE_SLOW the budget holds as such; past it, the
machine counts as slow and the budget is our own share, that of (command − bare) pairs (≤ OWN_EMIT,
≤ OWN_REQUEST, each times bare / BARE_SLOW: our share slows down with the machine as well). The test prints which it checked, and measures again, up to ATTEMPTS rounds, while it misses. On an idle desktop here Python starts in ~7.5 ms and emit in ~9."""
import json
import os
import statistics
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import rules_match  # noqa: E402
import wire  # noqa: E402
from testbus import Bus, CLI  # noqa: E402

POWER = os.path.realpath(os.path.join(HERE, "../hypr/scripts/power"))

EMIT_MS, REQUEST_MS, MATCH_MS, DELIVER_MS = 10, 20, 1, 1
BARE_SLOW = 7.0            # ms for `python3 -IS -c pass` past which the machine counts as slow
# Our share at BARE_SLOW. emit's is ~2.1 ms here at a 5.4 ms start and was 3.3 at 7.7 on GitHub's machine, where 3.0
# failed it by 0.03 ms on every round (#5061): the margin is what a regression adds, an import such as socket (+3.4 ms
# here) or json (+6)
OWN_EMIT, OWN_REQUEST = 4.0, 10.0
RUNS = 21
ATTEMPTS = 3             # rounds of RUNS pairs at most, check_process() says why
PYTHON = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable


def ms(fn):
    t = time.perf_counter()
    fn()
    return (time.perf_counter() - t) * 1000


def low(values):
    """The lower quartile: what a run takes when the machine lets it, with the stray slow ones left out. A median
    still swings by milliseconds here when another process wakes at the wrong moment (the broker itself, taking the
    CPU for the signal just sent), while a regression such as importing json lifts every run alike."""
    return statistics.quantiles(values, n=4)[0]


def paired(fn, bare, runs=RUNS):
    """(fn's time, bare's time, the pairs' difference), each low(): fn and bare in turn, after a warm-up."""
    fn(), bare()
    pairs = [(ms(fn), ms(bare)) for _ in range(runs)]
    return low([a for a, _ in pairs]), low([b for _, b in pairs]), low([a - b for a, b in pairs])


def run(args, env):
    r = subprocess.run(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert r.returncode == 0, r.stderr


class PerfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bus = Bus().start()

    @classmethod
    def tearDownClass(cls):
        cls.bus.stop()

    def check_process(self, what, args, budget, own):
        """Measured again, up to ATTEMPTS times, while a measurement misses: a busy machine (the whole suite at once,
        #4043) lifts one round's quartiles by milliseconds at random, while a regression lifts every round alike."""
        for attempt in range(1, ATTEMPTS + 1):
            took, bare, share = paired(lambda: run(args, self.bus.env), lambda: run([PYTHON, "-IS", "-c", "pass"], {}))
            print(f"\n{what}: {took:.1f} ms (python3 -IS alone: {bare:.1f} ms; budget {budget} ms)", file=sys.stderr)
            if bare <= BARE_SLOW:
                value, limit = took, budget
            else:
                # Our own share slows down with the machine too: 4 ms idle is 8 when Python starts twice as slowly
                value, limit = share, own * bare / BARE_SLOW
                print(f"  a busy or slow machine: checking our own share, {share:.1f} ms ≤ {limit:.1f} "
                      f"({own} × {bare:.1f} / {BARE_SLOW})", file=sys.stderr)
            if value <= limit or attempt == ATTEMPTS:
                break
            print(f"  missed it: measuring again ({attempt + 1} of {ATTEMPTS})", file=sys.stderr)
        self.assertLessEqual(value, limit, what)

    def test_emit_process(self):
        s, w = self.bus.watcher(["user.perf"])
        with s, w:
            self.check_process("emit", [CLI, "emit", "user.perf", "n=1"], EMIT_MS, OWN_EMIT)
            self.assertEqual(json.loads(w.readline())["t"], "user.perf")   # they did arrive

    def test_request_process(self):
        self.check_process("request", [CLI, "emit", "sleep.request", "by=perf"], REQUEST_MS, OWN_REQUEST)

    def test_power_process(self):
        """The Sleep button's own path (hypr/scripts/power, #3753): asks, and would sleep at once with no rule."""
        self.check_process("power sleep", [POWER, "sleep", "--dry-run"], REQUEST_MS, OWN_REQUEST)

    def test_match_200_patterns(self):
        pats = [f"area{i}.thing{i}" for i in range(150)] + [f"area{i}.*" for i in range(40)] + \
               [f"*.event{i}" for i in range(10)]
        match = wire.matcher(pats)
        topics = ["mail.new", "area39.deep.thing", "x.event9", "nothing.here"] * 250
        t = time.perf_counter()
        hits = sum(match(x) for x in topics)
        per = (time.perf_counter() - t) * 1000 / len(topics)
        print(f"\nmatch, 200 patterns: {per * 1000:.1f} µs a signal", file=sys.stderr)
        self.assertEqual(hits, 500)
        self.assertLessEqual(per, MATCH_MS)

    def test_match_200_rules(self):
        cond = [{"field": "from", "op": "contains", "value": "matti"}, {"field": "n", "op": "lt", "value": 5}]
        during = [{"topic": "place.current", "field": "place", "op": "eq", "value": "home"}]
        rules = ([{"id": f"a{i}", "on": f"area{i % 50}.thing", "if": cond, "while": during} for i in range(150)] +
                 [{"id": f"b{i}", "on": f"area{i}.*", "if": cond} for i in range(40)] +
                 [{"id": f"c{i}", "on": "mail.new", "if": cond, "while": during} for i in range(10)])
        index = rules_match.Index(rules)
        state = {"t": "place.current", "data": {"place": "Home"}}
        current = lambda t, k="": state  # noqa: E731
        msgs = [{"t": t, "data": {"from": "Matti <m@x>", "n": 3}}
                for t in ("mail.new", "area3.thing", "area39.deep", "nothing.here")] * 250
        t = time.perf_counter()
        hits = sum(len(index.fired(m, current)) for m in msgs)
        per = (time.perf_counter() - t) * 1000 / len(msgs)
        print(f"\nmatch, 200 rules: {per * 1000:.1f} µs a signal", file=sys.stderr)
        self.assertEqual(hits, 250 * (10 + 3 + 1 + 1))
        self.assertLessEqual(per, MATCH_MS)

    def test_deliver_to_watchers(self):
        # Closed at the end: left open, these unread user.* watchers took every later test's user.perf too (#4043)
        streams = [self.bus.watcher(["user.*"]) for _ in range(10)]
        for st in streams:
            self.addCleanup(st[0].close)
            self.addCleanup(st[1].close)
        watchers = [f for _, f in streams]
        s, f = self.bus.stream()
        self.addCleanup(s.close)
        self.addCleanup(f.close)
        n = 200
        t = time.perf_counter()
        for i in range(n):
            self.bus.send(f, {"op": "emit", "msg": {"t": f"user.d{i}"}})     # one topic each: under the flood limit
        for w in watchers:
            for _ in range(n):
                w.readline()
        per = (time.perf_counter() - t) * 1000 / n
        print(f"\ndeliver to 10 watchers: {per:.3f} ms a signal", file=sys.stderr)
        self.assertLessEqual(per, DELIVER_MS)


if __name__ == "__main__":
    unittest.main()
