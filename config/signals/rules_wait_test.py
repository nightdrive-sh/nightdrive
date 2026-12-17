#!/usr/bin/env python3
"""A rule that fires when something doesn't happen (#3793): `python3 config/signals/rules_wait_test.py`.

Unit: unless is checked; a wait's conditions and actions are filled from the signal that started it; a new start with
the same conditions replaces the old one, a different one is a wait of its own, and WAITS_MAX stops a runaway; a once
rule leaves the file as its wait begins; cancel takes a wait once; removing a rule takes its waits, restoring brings
them back. On a bus (testbus.py): a reply in time cancels and nothing runs; none runs the rule with the first signal;
a wait already in the file when the bus starts (a restart) still fires; `rules add --unless --within` and --card.
"""
import json, os, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import rules_store  # noqa: E402
import rules_wait  # noqa: E402
from testbus import Bus  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))
SENT = {"t": "mail.sent", "id": "s1", "data": {"thread": "thread:0001", "subject": "Offer", "to": "matti@x"}}


def parent(**kw):
    r = {"id": "reply", "on": "mail.sent", "label": "Matti's reply", "created": 1,
         "unless": {"on": "mail.new", "if": [{"field": "thread", "op": "eq", "value": "{thread}"}], "within": 3600},
         "do": [{"type": "remind", "text": "No reply: {subject}"}]}
    return {**r, **kw}


class Unit(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        os.environ["HOME"] = self.home
        self.p = rules_store.path()
        os.makedirs(os.path.dirname(self.p))

    def test_problems(self):
        self.assertEqual(rules_store.problems(parent()), [])
        bad = parent(unless={"on": "mail.new", "within": 0})
        self.assertTrue(any("within" in x for x in rules_store.problems(bad)))
        self.assertTrue(rules_store.problems(parent(unless={"on": "mail.new", "within": 5, "x": 1})))
        self.assertTrue(rules_store.problems(parent(unless={"on": "BAD TOPIC", "within": 5})))
        self.assertTrue(rules_store.problems(parent(**{"for": 10})))
        held = parent(on="sleep.request", do=[{"type": "hold", "text": "x"}])
        self.assertTrue(any("hold" in x for x in rules_store.problems(held)))
        # A wait itself is a valid rule with an empty do; a plain rule still needs one
        self.assertEqual(rules_store.problems(rules_wait.wait_of(parent(), SENT, time.time())), [])
        self.assertTrue(rules_store.problems({"id": "x", "on": "unlock", "do": []}))

    def test_filled_from_the_first_signal(self):
        w = rules_wait.wait_of(parent(), SENT, 1000.0)
        self.assertEqual(w["on"], "mail.new")
        self.assertEqual(w["if"], [{"field": "thread", "op": "eq", "value": "thread:0001"}])
        self.assertEqual(w["on_expire"], [{"type": "remind", "text": "No reply: Offer"}])
        self.assertEqual(w["expires"], 4600.0)
        self.assertEqual((w["row"]["rule"], w["row"]["signal"]["id"]), ("reply", "s1"))
        self.assertTrue(w["id"].startswith("wait-") and w["once"] and w["app"] == "wait")
        big = {**SENT, "data": {**SENT["data"], "body": "x" * 9000}}
        self.assertNotIn("data", rules_wait.wait_of(parent(), big, 1000.0)["row"]["signal"])

    def test_begin_replaces_the_same_and_keeps_another(self):
        rules_store.write(self.p, [parent()])
        a, _ = rules_wait.begin(self.p, parent(), SENT, 1000.0)
        b, old = rules_wait.begin(self.p, parent(), SENT, 2000.0)
        self.assertEqual([o["id"] for o in old], [a["id"]])
        other = {**SENT, "data": {**SENT["data"], "thread": "thread:0002"}}
        c, old = rules_wait.begin(self.p, parent(), other, 2000.0)
        self.assertEqual(old, [])
        ids = [r["id"] for r in rules_store.read(self.p)]
        self.assertEqual(ids, ["reply", b["id"], c["id"]])

    def test_waits_max(self):
        rules_store.write(self.p, [parent()])
        for i in range(rules_wait.WAITS_MAX):
            rules_wait.begin(self.p, parent(), {**SENT, "data": {"thread": str(i)}}, 1000.0)
        w, _ = rules_wait.begin(self.p, parent(), {**SENT, "data": {"thread": "one more"}}, 1000.0)
        self.assertIsNone(w)

    def test_once_rule_leaves_as_its_wait_begins(self):
        rules_store.write(self.p, [parent(once=True)])
        w, _ = rules_wait.begin(self.p, parent(once=True), SENT, 1000.0)
        self.assertEqual([r["id"] for r in rules_store.read(self.p)], [w["id"]])

    def test_cancel_once(self):
        rules_store.write(self.p, [parent()])
        w, _ = rules_wait.begin(self.p, parent(), SENT, time.time())
        self.assertTrue(rules_wait.cancel(self.p, w["id"]))
        self.assertFalse(rules_wait.cancel(self.p, w["id"]))
        self.assertFalse(rules_wait.cancel(self.p, "reply"))      # never a rule that isn't a wait

    def test_remove_and_restore_take_the_waits(self):
        rules_store.write(self.p, [parent()])
        w, _ = rules_wait.begin(self.p, parent(), SENT, time.time())
        gone = rules_store.remove("reply")
        self.assertEqual([g["id"] for g in gone], ["reply"])
        self.assertEqual(rules_store.read(self.p), [])
        rule, bad = rules_store.restore("reply")
        self.assertEqual(bad, [])
        self.assertEqual({r["id"] for r in rules_store.read(self.p)}, {"reply", w["id"]})


def read(f):
    return json.loads(f.readline())


def text(path):
    if not os.path.exists(path):
        return ""
    with open(path) as f:
        return f.read()


def wait_until(test, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = test()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("never happened")


class OnBus(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        self.out = os.path.join(self.bus.root, "out")
        os.makedirs(self.out)
        self.socks = []

    def tearDown(self):
        for s in self.socks:
            s.close()
        self.bus.stop()

    def watch(self, patterns):
        s, f = self.bus.watcher(patterns)
        self.socks += [f, s]
        return f

    def writer(self, name):
        return {"type": "run", "argv": ["sh", "-c", 'printf %s "$NIGHTDRIVE_SIGNAL" > "$0"',
                                        os.path.join(self.out, name)]}

    def rules(self):
        return rules_store.read(self.bus.rules_file())

    def test_reply_in_time_cancels(self):
        self.bus.start()
        self.bus.write_rules([parent(do=[self.writer("none")])])
        w = self.watch(["rule.*"])
        self.bus.datagram(SENT)
        started = read(w)
        self.assertEqual((started["t"], started["data"]["rule"]), ("rule.wait.started", "reply"))
        self.bus.datagram({"t": "mail.new", "data": {"thread": "thread:9999"}})    # another thread: nothing
        self.bus.datagram({"t": "mail.new", "id": "n2", "data": {"thread": "THREAD:0001"}})
        gone = read(w)
        self.assertEqual((gone["t"], gone["data"]["wait"], gone["data"]["signal"]),
                         ("rule.wait.cancelled", started["data"]["wait"], "n2"))
        self.assertEqual([r["id"] for r in self.rules()], ["reply"])
        self.assertEqual(os.listdir(self.out), [])

    def test_no_reply_runs_it_with_the_first_signal(self):
        self.bus.start()
        self.bus.write_rules([parent(do=[self.writer("none")], unless={**parent()["unless"], "within": 1})])
        w = self.watch(["rule.fired"])
        self.bus.datagram(SENT)
        fired = read(w)
        self.assertEqual((fired["data"]["rule"], fired["data"]["signal"]), ("reply", "s1"))
        self.assertTrue(fired["data"]["wait"].startswith("wait-"))
        got = wait_until(lambda: text(os.path.join(self.out, "none")))
        self.assertEqual(json.loads(got)["data"]["subject"], "Offer")
        wait_until(lambda: [r["id"] for r in self.rules()] == ["reply"])      # the runner claimed it

    def test_a_wait_outlives_the_bus(self):
        w = rules_wait.wait_of(parent(do=[self.writer("late")]), SENT, time.time() - 7200)
        os.makedirs(os.path.dirname(self.bus.rules_file()))
        rules_store.write(self.bus.rules_file(), [w])      # left by a bus that stopped before its time came
        self.bus.start()
        wait_until(lambda: os.path.exists(os.path.join(self.out, "late")))
        wait_until(lambda: self.rules() == [])

    def test_cli(self):
        env = self.bus.env
        p = subprocess.run([RULES_CLI, "add", "mail.sent", "--unless", "mail.new thread eq {thread}",
                            "--within", "3d", "--remind", "No reply: {subject}", "--json"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r["unless"], {"on": "mail.new", "within": 259200,
                                       "if": [{"field": "thread", "op": "eq", "value": "{thread}"}]})
        p = subprocess.run([RULES_CLI, "add", "mail.sent", "--unless", "mail.new", "--remind", "x"],
                           capture_output=True, text=True, env=env)
        self.assertIn("--within", p.stderr)
        p = subprocess.run([RULES_CLI, "add", "--card", "--rule", json.dumps({**parent(), "id": "c"})],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("1 h", json.loads(p.stdout)["Unless"])


if __name__ == "__main__":
    unittest.main()
