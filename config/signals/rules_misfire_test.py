#!/usr/bin/env python3
"""Rules that fired wrongly (#4687), each on a bus of its own (testbus.py) where it takes one: docs/signals.md's own
--for examples, as written, fire (a keyed state, another key's change between); a state sent again unchanged, and a
state's first value as the bus starts, fire nothing, unless the rule says login, also at a login whose runtime dir
kept the last session's states (#4943); a for count goes on across the bus's restart; a once rule leaves
the file before its actions, so a restart meanwhile doesn't fire it twice; an --instead rule over its rate lets the
request go; a time zone change moves the clock rules (Engine.on_signal's tzset)."""
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import rules_engine  # noqa: E402
import rules_rate  # noqa: E402
import rules_time  # noqa: E402
from testbus import Bus  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))
DOCS = os.path.realpath(os.path.join(HERE, "../../docs/signals.md"))


def read(f):
    return json.loads(f.readline())


def docs_for_examples():
    """Every `nightdrive rules add … --for …` in docs/signals.md: the code block's lines and the inline ones (which
    may wrap), as argument lists after `rules`."""
    with open(DOCS, encoding="utf-8") as f:
        text = f.read()
    found = [m.group(1) for m in re.finditer(r"(?<!`)`(nightdrive rules add [^`]*)`", text)]
    found += [line for line in text.splitlines() if line.startswith("nightdrive rules add ")]
    return [shlex.split(" ".join(f.split()))[1:] for f in found if " --for " in f]


class DocsExamplesTest(unittest.TestCase):
    """docs/signals.md's --for examples, made by `rules add` as written, fire as the docs say."""

    def signal(self, rule, key, now):
        # What each example's topic sends: a session waiting, an app's microphone on
        data = {"session.status": {"id": key, "status": "waiting"}, "mic.in_use": {"app": key, "on": True}}
        return {"t": rule["on"], "kind": "state", "key": key, "id": f"{key}-{now}", "ts": now, "data": data[rule["on"]]}

    def test_both_fire(self):
        examples = docs_for_examples()
        self.assertEqual(len(examples), 2, examples)
        home = tempfile.mkdtemp(prefix="docs")
        env = {**os.environ, "HOME": home, "XDG_RUNTIME_DIR": home}
        for args in examples:
            r = subprocess.run([RULES_CLI, *args[1:], "--check", "--json"], env=env, capture_output=True, text=True,
                               timeout=20)
            self.assertEqual(r.returncode, 0, (args, r.stderr))
            rule = json.loads(r.stdout)["rule"]
            states = {}
            d = rules_time.Durations()
            d.load([rule])

            def send(msg, now):
                states[(msg["t"], msg["key"])] = msg
                d.on_signal(msg, lambda t, k="": states.get((t, k)), now)
            send(self.signal(rule, "A", 0), 0)
            other = self.signal(rule, "B", 1)          # another session or app, then it stops: A's count goes on
            send(other, 1)
            send({**other, "id": "B-2", "data": {**other["data"], "status": "busy", "on": False}}, 2)
            self.assertEqual(d.tick(rule["for"] - 1), [], args)
            self.assertEqual([m["key"] for _, m in d.tick(rule["for"])], ["A"], args)


def until(check, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.05)
    return check()


class BusTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.out = os.path.join(self.bus.root, "out")
        os.makedirs(self.out)

    def tearDown(self):
        self.bus.stop()

    def writer(self, name, sleep=0):
        """A run action that adds a line to out/name, after sleep seconds."""
        return {"type": "run", "argv": ["sh", "-c", f'sleep {sleep}; echo x >> "$0"', os.path.join(self.out, name)]}

    def lines(self, name):
        try:
            with open(os.path.join(self.out, name)) as f:
                return len(f.readlines())
        except FileNotFoundError:
            return 0

    def fired(self):
        return [m["data"]["rule"] for m in self.bus.ask({"op": "recent", "n": 100, "patterns": ["rule.fired"]})["signals"]]

    def test_same_state_again_and_first_value(self):
        self.bus.write_rules([{"id": "ac", "on": "power.ac", "do": [{"type": "notify", "title": "x"}],
                               "if": [{"field": "on", "op": "eq", "value": True}]}])
        _, w = self.bus.watcher(["power.ac", "rule.fired"])
        for on in (True, True, False, True, True):
            self.bus.datagram({"t": "power.ac", "kind": "state", "data": {"on": on}})
        got = [read(w)["t"] for _ in range(6)]               # each passes the watchers still
        self.assertEqual(got, ["power.ac"] * 4 + ["rule.fired", "power.ac"])
        # The first true is how things stood (the bus's first minute), the second the same again: only false → true
        self.assertEqual(self.fired(), ["ac"])

    def test_login_rule_fires_on_the_first_value(self):
        """"At login, if I'm at work, start Lan Mouse" (#4931): with login it fires on the place as the session
        starts, which a rule without it doesn't; the same value again still fires neither."""
        work = [{"field": "place", "op": "eq", "value": "work"}]
        self.bus.write_rules([{"id": "plain", "on": "place.current", "if": work, "do": [self.writer("plain")]},
                              {"id": "login", "on": "place.current", "if": work, "login": True,
                               "do": [self.writer("login")]}])
        _, w = self.bus.watcher(["place.current", "rule.fired"])
        for place in ("work", "work", "", "work"):
            self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": place}})
        got = [read(w) for _ in range(7)]
        self.assertEqual([m["t"] for m in got].count("rule.fired"), 3, got)
        self.assertEqual(sorted(self.fired()), ["login", "login", "plain"])

    def relogin(self, login):
        """The bus's restart, with autostart.lua's login id written first when login is given (#4943): a login
        whose runtime dir outlived the last session (linger, an ssh session), which keeps states.json."""
        self.bus.down()
        if login:
            with open(os.path.join(self.bus.dir, "login"), "w") as f:
                f.write(login + "\n")
        self.bus.start()

    def place_rules(self, places):
        """The login rule and a plain one on place.current eq work, places sent, then another login's, as the bus
        starts again (relogin) and the session's sensor tells the place."""
        work = [{"field": "place", "op": "eq", "value": "work"}]
        self.bus.write_rules([{"id": "plain", "on": "place.current", "if": work, "do": [self.writer("plain")]},
                              {"id": "login", "on": "place.current", "if": work, "login": True,
                               "do": [self.writer("login")]}])
        _, w = self.bus.watcher(["place.current"])
        self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": places[0]}})
        read(w)

    def test_a_login_with_the_runtime_dir_kept_is_a_login(self):
        """#4943: work kept from the last session, work again at a new login: the login rule fires (it fired
        nothing, the same again); "" kept and work at the login: the plain rule doesn't (it took it for a change)."""
        for kept, want in (("work", ["login"]), ("", ["login"])):
            with self.subTest(kept=kept):
                self.bus.stop()
                self.bus = Bus().start()
                os.makedirs(self.out, exist_ok=True)
                self.place_rules([kept])
                self.relogin(f"second-{kept}")
                _, w = self.bus.watcher(["place.current", "rule.fired"])
                self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": "work"}})
                got = [read(w) for _ in range(1 + len(want))]
                self.assertEqual(sorted(m["data"]["rule"] for m in got if m["t"] == "rule.fired"), want, got)
                time.sleep(0.3)
                self.assertEqual(self.fired(), want)
                # After it, a change is a change again
                for place in ("", "work"):
                    self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": place}})
                self.assertTrue(until(lambda: len(self.fired()) == 3), self.fired())
                self.assertEqual(sorted(self.fired()), ["login", "login", "plain"])

    def test_a_restart_in_the_same_login_is_a_restart(self):
        """The bus restarted (a crash, an update) under the same login id: work kept and work again fires nothing,
        as before (#4687); a change fires both."""
        os.makedirs(self.bus.dir, exist_ok=True)
        with open(os.path.join(self.bus.dir, "login"), "w") as f:
            f.write("one\n")
        self.bus.down()
        self.bus.start()
        self.place_rules(["work"])
        self.relogin(None)
        self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": "work"}})
        self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": ""}})
        self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": "work"}})
        self.assertTrue(until(lambda: len(self.fired()) == 2), self.fired())
        time.sleep(0.3)
        self.assertEqual(sorted(self.fired()), ["login", "plain"])

    def test_for_goes_on_across_a_restart(self):
        self.bus.write_rules([{"id": "w", "on": "session.status", "for": 3, "do": [self.writer("w")],
                               "if": [{"field": "status", "op": "eq", "value": "waiting"}]}])
        _, w = self.bus.watcher(["session.status"])
        self.bus.datagram({"t": "session.status", "kind": "state", "data": {"id": "A", "status": "waiting"}})
        read(w)
        self.bus.down()
        self.bus.start()
        s, w = self.bus.watcher(["rule.fired"])
        s.settimeout(10)                                      # the count's 3 s from the state's own time
        self.assertEqual(read(w)["data"]["rule"], "w")      # no new signal: the kept state's own count

    def test_a_resend_keeps_the_values_time(self):
        """The same value again keeps the first one's ts, which a count resumes from after a restart (review's #3);
        after a restart, a new key's first value is a change, not a login's (review's #4)."""
        self.bus.write_rules([{"id": "new", "on": "session.status", "do": [{"type": "notify", "title": "x"}],
                               "if": [{"field": "status", "op": "eq", "value": "waiting"}]}])
        _, w = self.bus.watcher(["session.status"])
        began = round(time.time() - 30, 3)                    # a ts the bus takes as given: a moment ago
        for i in range(2):
            self.bus.datagram({"t": "session.status", "kind": "state", "ts": began + i,
                               "data": {"id": "A", "status": "waiting"}})
            read(w)
        kept, = self.bus.ask({"op": "state", "patterns": ["session.status"]})["signals"]
        self.assertEqual(kept["ts"], began)
        self.bus.down()
        self.bus.start()
        _, w = self.bus.watcher(["rule.fired"])
        self.bus.datagram({"t": "session.status", "kind": "state", "data": {"id": "B", "status": "waiting"}})
        self.assertEqual(read(w)["data"]["rule"], "new")

    def test_once_leaves_the_file_before_its_actions(self):
        self.bus.write_rules([{"id": "one", "on": "user.go", "once": True, "do": [self.writer("one", sleep=2)]}])
        self.bus.datagram({"t": "user.go"})
        for _ in range(100):
            with open(self.bus.rules_file()) as f:
                if json.load(f)["rules"] == []:
                    break
            time.sleep(0.02)
        else:
            self.fail("the once rule stayed in the file while its action ran")
        self.assertEqual(self.lines("one"), 0)               # taken out before its action was done
        self.bus.down()                                       # a restart meanwhile reads the file again
        self.bus.start()
        self.bus.datagram({"t": "user.go"})
        time.sleep(3)
        self.assertEqual(self.lines("one"), 1)

    def test_instead_over_its_rate_lets_the_request_go(self):
        self.bus.write_rules([{"id": "no", "on": "sleep.request", "instead": True,
                               "do": [{"type": "notify", "title": "x"}]}])
        answers = [self.bus.ask({"op": "request", "msg": {"t": "sleep.request", "kind": "request"}})["answer"]
                   for _ in range(rules_rate.RULE_BURST + 2)]
        self.assertEqual(answers, ["cancel"] * rules_rate.RULE_BURST + ["go", "go"])


class TimeZoneTest(unittest.TestCase):
    def test_a_clock_rules_while_and_the_hubs_rule(self):
        """At its time a clock rule asks its while; one marked for the Hub is never run here (#5735)."""
        now = datetime.datetime(2026, 11, 27, 17, 59).timestamp()
        rule = {"on": "clock", "at": "18:00", "do": [{"type": "notify", "title": "x"}]}
        at_home = [{"topic": "place.current", "field": "place", "op": "eq", "value": "home"}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "rules.json")
            with open(path, "w") as f:
                json.dump({"rules": [{**rule, "id": "home", "while": at_home}, {**rule, "id": "hub", "hub": True},
                                     {**rule, "id": "any"}]}, f)
            for place, fires in (("work", ["any"]), ("home", ["any", "home"])):
                e = rules_engine.Engine(lambda m: None, lambda t, k="", p=place: {"t": t, "data": {"place": p}}, print,
                                        path)
                fired = []
                e.fire = lambda r, msg, fired=fired: fired.append(r["id"])
                self.assertEqual({"home", "any"}, set(e.clock.due))
                e.clock.due = {k: now + 60 for k in e.clock.due}
                e.tick(now=now + 61)
                self.assertEqual(fires, sorted(fired))

    def test_time_zone_signal_moves_the_clock(self):
        """Engine.on_signal on time.zone: tzset, then the clock rules' times again (#4687)."""
        old = os.environ.get("TZ")
        root = tempfile.mkdtemp(prefix="tz")
        path = os.path.join(root, "rules.json")
        with open(path, "w") as f:
            json.dump({"rules": [{"id": "six", "on": "clock", "at": "18:00", "do": [{"type": "notify", "title": "x"}]}]},
                      f)
        try:
            os.environ["TZ"] = "Europe/Helsinki"
            time.tzset()
            e = rules_engine.Engine(lambda m: [], lambda t, k="": None, lambda line: None, path=path)
            before = e.clock.due["six"]
            os.environ["TZ"] = "America/New_York"         # what /etc/localtime's change is to a fresh process
            e.on_signal({"t": "time.zone", "kind": "state", "data": {"zone": "America/New_York"}})
            self.assertEqual(time.localtime(e.clock.due["six"]).tm_hour, 18)
            self.assertNotEqual(e.clock.due["six"], before)
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()


if __name__ == "__main__":
    unittest.main()
