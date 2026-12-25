#!/usr/bin/env python3
"""Rules on a running bus (#3752): `python3 config/signals/rules_engine_test.py`. A broker of its own (testbus.py)
fires a rule whose on, if and while hold, passes rule.fired, and runs its command with the signal; a while on a state
the bus hasn't seen holds nothing; a once rule fires once and leaves the file; an expired one runs on_expire; a rule
on a busy topic is held to its rate; `rules add`, `list`, `remove`, `test` from the command line."""
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import rules_engine  # noqa: E402
import rules_rate  # noqa: E402
from testbus import Bus  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))


def read(f, n=1):
    return [json.loads(f.readline()) for _ in range(n)]


def wait_for(path, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if os.path.exists(path) and os.path.getsize(path):
            time.sleep(0.05)
            with open(path) as f:
                return f.read()
        time.sleep(0.02)
    raise AssertionError(f"{path} never came")


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.out = os.path.join(self.bus.root, "out")

    def tearDown(self):
        self.bus.stop()

    def writer(self, name):
        """A run action that writes the signal it got to out/name."""
        os.makedirs(self.out, exist_ok=True)
        return {"type": "run", "argv": ["sh", "-c", 'printf %s "$NIGHTDRIVE_SIGNAL" > "$0"',
                                        os.path.join(self.out, name)]}

    def test_on_if_while_and_rule_fired(self):
        self.bus.write_rules([{"id": "home", "on": "unlock", "do": [self.writer("home")], "created": 1,
                               "while": [{"topic": "place.current", "field": "place", "op": "eq", "value": "home"}]},
                              {"id": "matti", "on": "mail.*", "do": [self.writer("matti")], "created": 2,
                               "if": [{"field": "from", "op": "contains", "value": "matti"}]}])
        _, w = self.bus.watcher(["rule.fired"])
        self.bus.datagram({"t": "unlock"})                      # no place yet: nothing
        self.bus.datagram({"t": "mail.new", "data": {"from": "pekka@x"}})
        self.bus.datagram({"t": "place.current", "kind": "state", "data": {"place": "Home"}})
        self.bus.datagram({"t": "unlock", "id": "u2"})
        fired = read(w)[0]
        self.assertEqual((fired["data"]["rule"], fired["data"]["signal"], fired["data"]["topic"]),
                         ("home", "u2", "unlock"))
        self.assertEqual(json.loads(wait_for(os.path.join(self.out, "home")))["id"], "u2")
        self.bus.datagram({"t": "mail.new", "data": {"from": "Matti@x"}})
        self.assertEqual(read(w)[0]["data"]["rule"], "matti")
        self.assertFalse(os.path.exists(os.path.join(self.out, "pekka")))

    def test_once_leaves_the_file(self):
        self.bus.write_rules([{"id": "one", "on": "user.go", "once": True, "do": [self.writer("one")]}])
        _, w = self.bus.watcher(["rule.fired"])
        for _ in range(3):
            self.bus.datagram({"t": "user.go"})
        self.assertEqual(read(w)[0]["data"]["rule"], "one")
        wait_for(os.path.join(self.out, "one"))
        for _ in range(100):
            with open(self.bus.rules_file()) as f:
                if json.load(f)["rules"] == []:
                    break
            time.sleep(0.05)
        else:
            self.fail("the once rule stayed in the file")
        self.assertEqual(self.bus.ask({"op": "recent", "patterns": ["rule.fired"]})["signals"].__len__(), 1)

    def test_expiry_runs_on_expire(self):
        self.bus.write_rules([{"id": "late", "on": "user.never", "expires": time.time() + 0.5,
                               "do": [self.writer("never")], "on_expire": [self.writer("expired")]}])
        self.assertEqual(json.loads(wait_for(os.path.join(self.out, "expired"))), {})
        self.assertFalse(os.path.exists(os.path.join(self.out, "never")))

    def test_rate(self):
        self.bus.write_rules([{"id": "busy", "on": "user.*", "do": [{"type": "notify", "title": "x"}]}])
        _, w = self.bus.watcher(["rule.fired"])
        for i in range(30):
            self.bus.datagram({"t": f"user.t{i}"})
        self.bus.datagram({"t": "user.end"})
        time.sleep(0.3)
        got = self.bus.ask({"op": "recent", "n": 100, "patterns": ["rule.fired"]})["signals"]
        self.assertEqual(len(got), rules_rate.RULE_BURST)
        self.assertIn("fired too often", self.bus.stop())

    def test_command_line(self):
        env = self.bus.env

        def rules(*args):
            import subprocess
            return subprocess.run([RULES_CLI, *args], env=env, capture_output=True, text=True, timeout=20)
        r = rules("add", "mail.new", "--if", "from contains matti", "--notify", "Matti replied", "--body",
                  "{subject}", "--label", "Matti", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        rid = json.loads(r.stdout)["id"]
        self.assertEqual(rules("add", "unlock", "--notify", "x", "--at", "18:00").returncode, 2)
        r = rules("add", "clock", "--at", "18:00", "--days", "sun,fri", "--remind", "Bins", "--json")
        self.assertEqual(json.loads(r.stdout)["days"], ["sun", "fri"])
        listed = json.loads(rules("list", "--json").stdout)["rules"]
        self.assertEqual(len(listed), 2)
        fired = json.loads(rules("test", "mail.new", "from=matti@x", "--json").stdout)["fired"]
        self.assertEqual([f["id"] for f in fired], [rid])
        self.assertIn(f"rules restore {rid}", rules("remove", rid).stdout)
        self.assertEqual(rules("restore", rid).returncode, 0)
        self.assertIn("Matti", rules("show", rid).stdout)
        # #4690: one action as an object, as rules_store takes it, and Claude's too
        for by in ([], ["--by", "claude"]):
            r = rules("add", "--rule", '{"on": "user.go", "do": {"type": "notify", "title": "Go"}}', "--json", *by)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["do"], [{"type": "notify", "title": "Go"}])
        # #5801: what asks the user each time isn't allowed once for good inside a rule of Claude's; the user's own may
        record = json.dumps({"on": "unlock", "do": {"type": "tool", "tool": "screen_recording_start", "args": {"area": "screen"}}})
        r = rules("add", "--rule", record, "--by", "claude", "--card")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("asks the user each time", r.stderr)
        self.assertEqual(rules("add", "--rule", record, "--check").returncode, 0)
        # #4690: a default rule as the bus fires it: its when, and not one its source shows itself (shown_by)
        fired = lambda *a: [f["id"] for f in json.loads(rules("test", *a, "--json").stdout)["fired"]]  # noqa: E731
        self.assertEqual(fired("battery.low", "percent=10"), [])
        self.assertEqual(fired("unit.failed", "unit=x.service", "notify=false"), [])
        self.assertEqual(fired("unit.failed", "unit=x.service", "notify=true"), ["default:unit.failed"])


if __name__ == "__main__":
    unittest.main()
