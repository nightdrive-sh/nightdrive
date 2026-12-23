#!/usr/bin/env python3
"""The rule store and its actions (#3752): `python3 config/signals/rules_store_test.py`. A rule is made whole (do as a
list, an id, by), checked as a whole (each problem told, nothing kept), removed and restored; an expired one can't
come back. An action's problems, a tool action against a tool's schema, {field}s filled from the signal, and which
rules the broker may send itself. The runner: a run action gets the signal in NIGHTDRIVE_SIGNAL, and a once rule is
gone from the file after it."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import rules_store  # noqa: E402

NOTIFY = {"type": "notify", "title": "Matti replied", "body": "{subject}"}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.old = os.environ.get("HOME")
        os.environ["HOME"] = self.home.name

    def tearDown(self):
        os.environ["HOME"] = self.old
        self.home.cleanup()

    def test_add_remove_restore(self):
        r, bad = rules_store.add({"on": "mail.new", "do": NOTIFY, "label": "Matti", "if": [], "while": []}, now=100)
        self.assertEqual(bad, [])
        self.assertEqual((r["do"], r["by"], r["created"], r["id"][0]), ([NOTIFY], "user", 100, "r"))
        self.assertNotIn("if", r)
        self.assertEqual([x["id"] for x in rules_store.read()], [r["id"]])
        self.assertEqual([g["id"] for g in rules_store.remove(r["id"])], [r["id"]])
        self.assertEqual(rules_store.read(), [])
        self.assertEqual(rules_store.removed()[0]["why"], "removed")
        back, bad = rules_store.restore(r["id"])
        self.assertEqual((back["id"], bad), (r["id"], []))
        self.assertEqual(len(rules_store.read()), 1)
        self.assertIsNone(rules_store.restore("nope")[0])

    def test_expired_stays_removed(self):
        r, _ = rules_store.add({"on": "unlock", "do": NOTIFY, "expires": 2000, "once": True}, now=1000)
        rules_store.remove(r["id"], now=1500)
        back, bad = rules_store.restore(r["id"], now=3000)
        self.assertIsNone(back)
        self.assertIn("expires: already past", bad)

    def test_problems_keep_nothing(self):
        r, bad = rules_store.add({"on": "mail.new", "do": [], "once": "yes", "by": "robot", "extra": 1,
                                  "on_expire": [NOTIFY], "label": "x" * 200})
        self.assertIsNone(r)
        for text in ("unknown key 'extra'", "do: a list", "once:", "by:", "on_expire needs expires", "label:"):
            self.assertTrue(any(text in p for p in bad), (text, bad))
        self.assertFalse(os.path.exists(rules_store.path()))

    def test_a_broken_file_is_no_rules(self):
        os.makedirs(os.path.dirname(rules_store.path()))
        with open(rules_store.path(), "w") as f:
            f.write("{not json")
        self.assertEqual(rules_store.read(), [])
        self.assertTrue(rules_store.add({"on": "x", "do": NOTIFY})[0])


class ActionsTest(unittest.TestCase):
    def test_problems(self):
        self.assertEqual(actions.problems(NOTIFY), [])
        self.assertEqual(actions.problems({"type": "run", "argv": ["backup", "--now"]}), [])
        for a, text in (({"type": "beep"}, "type is one of"), ({"type": "notify"}, "needs title"),
                        ({"type": "run", "argv": "rm -rf"}, "argv is a list"),
                        ({"type": "notify", "title": "x", "urgency": "loud"}, "urgency"),
                        ({"type": "claude", "text": "x", "model": "y"}, "unknown key 'model'"),
                        ({"type": "tool", "tool": "x", "args": [1]}, "args is an object")):
            self.assertTrue(any(text in p for p in actions.problems(a)), (a, actions.problems(a)))

    def test_hold_only_on_a_request(self):
        hold = {"type": "hold", "text": "Phone on the charger"}
        self.assertEqual(rules_store.problems({"id": "r", "on": "sleep.request", "do": [hold]}), [])
        for r, text in (({"on": "wake", "do": [hold]}, "only on a request"),
                        ({"on": "sleep.request", "do": [hold], "instead": True}, "one or the other"),
                        ({"on": "sleep.request", "do": [hold], "for": 60}, "not with for"),
                        ({"on": "sleep.request", "do": [NOTIFY], "expires": 2e9, "on_expire": [hold]},
                         "on_expire: no hold")):
            self.assertTrue(any(text in p for p in rules_store.problems({"id": "r", **r})),
                            (r, rules_store.problems({"id": "r", **r})))

    def test_tool_against_its_schema(self):
        sys.path.insert(0, os.path.join(HERE, "../mcp"))
        import registry
        spec = {"name": "deck_control", "class": "change", "area": "deck", "description": "x",
                "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["play"]}},
                                "required": ["action"], "additionalProperties": False},
                "command": ["deck", "{action}"]}
        tools = {"deck_control": registry.Tool(spec, HERE, "test"),
                 "own": registry.Tool({**spec, "name": "own", "command": None}, HERE, "test")}
        ok = {"type": "tool", "tool": "deck_control", "args": {"action": "play"}}
        self.assertEqual(actions.problems(ok, tools), [])
        self.assertTrue(actions.problems({**ok, "args": {"action": "dance"}}, tools))
        self.assertTrue(actions.problems({**ok, "tool": "nope"}, tools))
        self.assertTrue(any("server's own" in p for p in actions.problems({**ok, "tool": "own"}, tools)))

    def test_fill(self):
        msg = {"t": "mail.new", "key": "work", "data": {"subject": "Hi", "n": 3, "who": {"name": "Matti"}}}
        self.assertEqual(actions.fill("{subject} ({n}) {who.name} {@key} {missing}.", msg), "Hi (3) Matti work .")
        a = actions.filled({"type": "run", "argv": ["echo", "{subject}; rm -rf ~"]}, {"data": {"subject": "x"}})
        self.assertEqual(a["argv"], ["echo", "x; rm -rf ~"])            # one word, never a shell line

    def test_who_sends(self):
        self.assertTrue(actions.broker_may_send({"do": [NOTIFY]}))
        self.assertFalse(actions.broker_may_send({"do": [NOTIFY], "once": True}))
        self.assertFalse(actions.broker_may_send({"do": [NOTIFY, {"type": "run", "argv": ["x"]}]}))


class RunnerTest(unittest.TestCase):
    def test_a_recording_is_never_run_by_a_rule_of_claudes(self):
        """One made before it was refused, or restored"""
        sys.path.insert(0, os.path.join(HERE, "../mcp"))
        import run
        ran = []
        a = {"type": "tool", "tool": "screen_recording_start", "args": {"area": "screen"}}
        with mock.patch.object(run, "run", lambda t, args: ran.append(t.name)), mock.patch.object(actions, "log"):
            with self.assertRaisesRegex(RuntimeError, "asks the user each time"):
                actions.tool(a, {"id": "r", "by": "claude"})
            self.assertEqual(ran, [])
            actions.tool(a, {"id": "r"})
        self.assertEqual(ran, ["screen_recording_start"])

    def test_run_and_once(self):
        with tempfile.TemporaryDirectory() as home:
            env = {**os.environ, "HOME": home}
            out = os.path.join(home, "got.json")
            os.environ["HOME"], old = home, os.environ["HOME"]
            try:
                rule, _ = rules_store.add({"on": "user.x", "once": True,
                                           "do": {"type": "run",
                                                  "argv": ["sh", "-c", 'printf %s "$NIGHTDRIVE_SIGNAL" > ' + out]}})
            finally:
                os.environ["HOME"] = old
            job = json.dumps({"rule": rule, "signal": {"t": "user.x", "data": {"a": 1}}, "why": "fired"})
            p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "actions.py")],
                               env={**env, "NIGHTDRIVE_RULE_JOB": job}, capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            with open(out) as f:
                self.assertEqual(json.load(f)["data"], {"a": 1})
            with open(os.path.join(home, ".local/state/nightdrive/rules.json")) as f:
                self.assertEqual(json.load(f)["rules"], [])


if __name__ == "__main__":
    unittest.main()
