#!/usr/bin/env python3
"""Steps the user does themselves (#4205): `.github/ci/check.py --test plugins/tasks/lib/steps_test.py`. A session adds
one with `tasks edit --step TEXT --cmd CMD`; the row has them as steps; Claude's done leaves the task in Review with
them; the user's Done without a terminal to ask is refused while one is open, and --steps-done ticks them and marks it
done in one change, which one restore takes back; `tasks step` ticks, unticks and removes them."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import steps  # noqa: E402
from ics import Task  # noqa: E402


class Field(unittest.TestCase):
    def test_none_at_first(self):
        self.assertEqual(steps.of(Task.new("x")), [])

    def test_add_tick_remove(self):
        t = Task.new("x")
        steps.add(t, "  Update   the Hub ", "ssh hub 'nightdrive update'; echo done, ok")
        steps.add(t, "Send the TestFlight build")
        # Written and read again: commas, semicolons and quotes survive the VTODO's escaping
        t = Task(str(t))
        self.assertEqual([(s["text"], s["cmd"]) for s in steps.of(t)],
                         [("Update the Hub", "ssh hub 'nightdrive update'; echo done, ok"),
                          ("Send the TestFlight build", "")])
        self.assertEqual(len(steps.open_steps(t)), 2)
        steps.tick(t, "1")
        self.assertTrue(steps.of(t)[0]["done"])
        self.assertEqual([s["text"] for s in steps.open_steps(t)], ["Send the TestFlight build"])
        steps.tick(t, "1", on=False)
        self.assertEqual(len(steps.open_steps(t)), 2)
        steps.remove(t, "all")
        self.assertIsNone(t.line(steps.STEPS))

    def test_a_commands_shared_indent_goes(self):
        # One copied from under a list (#6216): not the first line's alone, and a continued line keeps its own
        t = Task.new("x")
        steps.add(t, "Run", "\n   rsync -a \\\n     --delete a b\n   echo done\n")
        self.assertEqual(steps.of(t)[0]["cmd"], "rsync -a \\\n  --delete a b\necho done")

    def test_wrong_ones_are_refused(self):
        t = Task.new("x")
        with self.assertRaises(ValueError):
            steps.add(t, "   ")
        with self.assertRaises(ValueError):
            steps.tick(t, "1")       # none yet
        steps.add(t, "Restart")
        for k in ("0", "2", "one"):
            with self.assertRaises(ValueError):
                steps.tick(t, k)

    def test_ids_name_a_step_after_another_goes(self):
        # Quick tasks name a step by its id (#4488): removing one before it mustn't make it another
        t = Task.new("x")
        steps.add(t, "One")
        steps.add(t, "Two")
        two = steps.of(t)[1]["id"]
        steps.remove(t, "1")
        steps.tick(t, two)
        self.assertEqual([(s["text"], bool(s["done"])) for s in steps.of(t)], [("Two", True)])
        self.assertEqual(steps.of(t)[0]["id"], two)

    def test_a_step_from_before_ids_gets_one_when_written(self):
        t = Task.new("x")
        t.set(steps.STEPS, json.dumps([{"text": "Old", "cmd": "", "done": ""}]))
        self.assertNotIn("id", steps.of(t)[0])
        steps.tick(t, "1")              # named by its place, then written with an id
        self.assertRegex(steps.of(t)[0]["id"], r"^s[0-9a-f]{7}$")

    def test_an_unreadable_field_is_none(self):
        t = Task.new("x")
        t.set(steps.STEPS, "not json")
        self.assertEqual(steps.of(t), [])


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, **env):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv, **env):
        p = self.run_cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_a_session_adds_them(self):
        t = self.ok("add", "Ship it")
        n = str(t["number"])
        self.ok("edit", "--step", "Update the Hub", "--cmd", "nightdrive hub update", n, NIGHTDRIVE_MCP="1")
        r = self.ok("edit", "--step", "Restart Quickshell", n)
        first = self.ok("show", n)["steps"][0]
        self.assertRegex(first.pop("id"), r"^s[0-9a-f]{7}$")
        self.assertEqual(first, {"text": "Update the Hub", "cmd": "nightdrive hub update", "done": "", "icon": "terminal"})
        self.assertEqual(len(self.ok("show", n)["steps"]), 2)
        # The step's undo takes it away again
        self.ok("restore", r["undo"])
        self.assertEqual([s["text"] for s in self.ok("show", n)["steps"]], ["Update the Hub"])
        # --cmd alone has no step to go with
        self.assertEqual(self.run_cli("edit", "--cmd", "ls", n).returncode, 1)

    def test_the_users_done_asks_first(self):
        t = self.ok("add", "Ship it")
        n = str(t["number"])
        self.ok("edit", "--step", "Update the Hub", "--cmd", "nightdrive hub update", n)
        # Claude's done: Review, the step still open, for the user to see
        r = self.ok("done", n, NIGHTDRIVE_MCP="1")
        self.assertEqual((r["done"], r["ready"], r["steps"][0]["done"]), (False, True, ""))
        # The user's, where nothing can ask: refused, saying which and how
        p = self.run_cli("done", n)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Update the Hub", p.stderr)
        self.assertIn("--steps-done", p.stderr)
        self.assertFalse(self.ok("show", n)["done"])
        # Yes: ticked and done in one change, which one restore takes back whole
        r = self.ok("done", "--steps-done", n)
        self.assertTrue(r["done"])
        self.assertTrue(r["steps"][0]["done"])
        self.ok("restore", r["undo"])
        back = self.ok("show", n)
        self.assertEqual((back["done"], back["steps"][0]["done"]), (False, ""))

    def test_ticked_steps_dont_ask(self):
        t = self.ok("add", "Ship it")
        n = str(t["number"])
        self.ok("edit", "--step", "Update the Hub", n)
        self.ok("edit", "--step", "Send the build", n)
        r = self.ok("step", "--tick", "all", n)
        self.assertTrue(all(s["done"] for s in r["steps"]))
        self.ok("step", "--untick", "2", n)
        self.assertEqual(self.run_cli("done", n).returncode, 1, "step 2 open again")
        self.ok("step", "--remove", "2", n)
        self.assertTrue(self.ok("done", n)["done"])
        self.assertEqual(self.run_cli("step", n).returncode, 1, "one of --tick, --untick, --remove")


if __name__ == "__main__":
    unittest.main()
