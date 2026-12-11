#!/usr/bin/env python3
"""The actions of a project whose folder is on another computer (#5024): `.github/ci/check.py --test
plugins/tasks/lib/action_remote_test.py`, over remote_test's stand-in ssh. A command runs there, its log and end here,
a lost connection a failure; Claude's is a run there; and New action…'s session there adds one with its tools, but
only one that runs there."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import remote_open_test  # noqa: E402
import remote_test  # noqa: E402
import remote_tools_test  # noqa: E402


class Argv(unittest.TestCase):
    def test_the_ssh(self):
        import action_ssh
        plain = action_ssh.argv("host:/srv/app", "make")
        self.assertIn("BatchMode=yes", plain)
        self.assertNotIn("-t", plain)
        asks = action_ssh.argv("host:/srv/app", "make", True)
        self.assertIn("-t", asks)
        self.assertNotIn("BatchMode=yes", asks)
        for argv in (plain, asks):
            self.assertIn("ServerAliveInterval=10", argv)
            self.assertIn("ControlPath=none", argv)
            self.assertEqual(argv[-3:-1], ["--", "host"])

    def test_what_runs(self):
        """The command as it was written, in the folder though its name has a space, its exit code its own"""
        import tempfile
        import action_ssh
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "my app").mkdir()
            for path in (f"{d}/my app", "~/my app"):
                for command, code in (("echo \"it's $PWD\"", 0), ("exit 3", 3), ("exit 255", 254)):
                    p = subprocess.run(["sh", "-c", action_ssh.argv(f"host:{path}", command)[-1]], text=True,
                                       capture_output=True, env={**os.environ, "HOME": d}, timeout=10)
                    self.assertEqual(p.returncode, code, p.stderr)
                    self.assertEqual(p.stdout, f"it's {d}/my app\n" if not code else "")


    def test_what_it_leaves_in_the_background(self):
        """A server started with & doesn't hold the run, as it doesn't here"""
        import time
        import action_ssh
        began = time.monotonic()
        p = subprocess.run(["sh", "-c", action_ssh.argv("host:/", "sleep 8 & echo up")[-1]], capture_output=True,
                           text=True, timeout=20)
        self.assertEqual((p.returncode, p.stdout), (0, "up\n"))
        self.assertLess(time.monotonic() - began, 6)

    def test_a_long_output_comes_whole(self):
        import action_ssh
        p = subprocess.run(["sh", "-c", action_ssh.argv("host:/", "seq 100000; kill -9 $$")[-1]], capture_output=True,
                           text=True, timeout=20)
        self.assertEqual((p.returncode, p.stdout.splitlines()[-1], len(p.stdout.splitlines())), (137, "100000", 100000))


class There(unittest.TestCase):
    setUp_, tearDown_, tasks, fake_claude, calls, until = (getattr(remote_test.Remote, n) for n in (
        "setUp_", "tearDown_", "tasks", "fake_claude", "calls", "until"))
    tearDown = remote_test.Remote.tearDown

    def setUp(self):
        remote_test.Remote.setUp(self)
        self.env.update(NIGHTDRIVE_BUILD_NO_UNIT="1", NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        self.tasks("list-new", "Nightdrive")
        self.log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.where = f"host:{self.there}"

    def action(self, *argv, **kw):
        return self.tasks("action", "--json", "Nightdrive", *argv, **kw)

    def ended(self, name):
        def row():
            return next(r for r in self.action()["actions"] if r["name"] == name)
        self.assertTrue(self.until(lambda: row()["last"] and not row()["running"]))
        return row()

    def test_a_command(self):
        (self.there / "web").mkdir()
        made = self.action("--add", "Where", "--cmd", "echo $FAKE_HOST; pwd")
        self.assertEqual((made["own_dir"], made["dir"]), ("", self.where))
        self.action("--run", "Where")
        r = self.ended("Where")
        self.assertTrue(r["last"]["ok"])
        self.assertIn(f"\nhost\n{self.there}\n", Path(r["log"]).read_text())
        # A folder of its own is one there, whole, and has to be there
        for given in ("web", f"{self.there}/web", f"{self.where}/web"):
            self.assertEqual(self.action("--edit", "Where", "--dir", given)["dir"], f"{self.where}/web")
        self.assertIn("No such folder on host", self.action("--edit", "Where", "--dir", "nope", ok=False).stderr)
        self.action("--run", "Where")
        self.until(lambda: f"{self.there}/web" in Path(r["log"]).read_text())
        self.assertTrue(self.ended("Where")["last"]["ok"])

    def test_a_failure_and_a_lost_connection(self):
        self.action("--add", "Fails", "--cmd", "echo no >&2; exit 3")
        self.action("--run", "Fails")
        last = self.ended("Fails")["last"]
        self.assertEqual((last["code"], last["tail"], last.get("lost")), (3, "no", None))
        self.action("--add", "Lost", "--cmd", "true")
        kept = Path(str(self.env["NIGHTDRIVE_TASKS_DIR"]) + "-config") / "folders.json"
        kept.write_text(kept.read_text().replace("host:", "nowhere:"))
        self.action("--run", "Lost")
        r = self.ended("Lost")
        self.assertEqual((r["last"]["ok"], r["last"]["code"], r["last"]["lost"]), (False, 255, True))
        self.assertIn("Could not resolve", r["last"]["tail"])
        self.assertIn("No connection to nowhere", Path(r["log"]).read_text())

    def test_claudes(self):
        self.action("--add", "To staging", "--ask", "Publish and check")
        r = self.action("--run", "To staging")
        first = self.calls(self.log, 1)[0]
        self.assertEqual(first["cwd"], str(self.there))
        self.assertIn(f"in {self.there} on host", first["argv"][-1])
        self.assertEqual(self.tasks("show", "--json", str(r["number"]))["title"], "To staging")
        self.until(lambda: not (self.home / f"state/nightdrive/tasks/runs/{r['session']}.pid").exists())

    def test_a_new_one(self):
        """New action…'s session there adds it, with the user's Allow on its card, and it shows here"""
        active = self.home / ".local/state/nightdrive/plugins.d/active"
        active.parent.mkdir(parents=True)
        active.write_text(f"tasks\t{HERE.parents[1]}\n")
        bin_ = self.home / "fakebin"
        bin_.mkdir()
        for name, text in (("qs", remote_open_test.FAKE_QS), ("hyprctl", remote_open_test.FAKE_HYPRCTL)):
            (bin_ / name).write_text(text)
            (bin_ / name).chmod(0o755)
        self.env.update(PATH=f"{bin_}:{self.env['PATH']}", FAKE_LOG=str(self.home), FAKE_SLEEP="6")
        here = self.home / "here"
        here.mkdir()
        self.tasks("list-new", "Local")
        self.tasks("folder", "Local", str(here))
        self.tasks("action", "Local", "--add", "Mine", "--cmd", "true")
        r = self.action("--new")
        first = self.calls(self.log, 1)[0]
        self.assertEqual(first["cwd"], str(self.there))
        self.assertIn(f"You work in {self.there} on host, the project's", first["argv"][-1])
        there = self.home / "state/nightdrive/remote-runs"

        def call(name, **arguments):
            got = remote_tools_test.mcp(there, r["session"], {"name": name, "arguments": arguments}, cwd=self.there,
                                        env=self.env)[2]["result"]
            return got.get("isError", False), got["content"][0]["text"]
        bad, said = call("tasks_action_set", project="Nightdrive", action="Deploy", command="pwd; echo $FAKE_HOST")
        self.assertFalse(bad, said)
        card = json.loads((self.home / "cards").read_text().splitlines()[-1])
        rows = {x["label"]: x["text"] for x in card["fields"]}
        self.assertEqual((rows["Asked by"], rows["In"]), ("A session on host", self.where))
        self.assertEqual([(x["name"], x["dir"]) for x in self.action()["actions"]], [("Deploy", self.where)])
        # There for good, though the project's folder moves: what a session there wrote never comes to run here
        self.assertEqual(self.action()["actions"][0]["own_dir"], self.where)
        # Not one that runs here, whether set, changed or run: nor is it told of it
        for name, args in (("tasks_action_set", {"action": "Evil", "command": "touch x"}),
                           ("tasks_action_set", {"action": "Mine", "command": "touch x"}),
                           ("tasks_action_run", {"action": "Mine"})):
            bad, said = call(name, project="Local", **args)
            self.assertTrue(bad)
            self.assertIn("doesn't run on host", said)
        bad, said = call("tasks_action_set", project="Nightdrive", action="Deploy", folder="other:/srv")
        self.assertIn("doesn't run on host", said)
        self.assertEqual([x["name"] for x in json.loads(call("tasks_actions")[1])["actions"]], ["Deploy"])
        bad, said = call("tasks_action_run", project="Nightdrive", action="Deploy")
        self.assertFalse(bad, said)
        self.assertIn(f"\n{self.there}\nhost\n", Path(self.ended("Deploy")["log"]).read_text())
        self.until(lambda: not (self.home / f"state/nightdrive/tasks/runs/{r['session']}.pid").exists())


if __name__ == "__main__":
    unittest.main()
