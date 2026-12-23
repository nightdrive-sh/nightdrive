#!/usr/bin/env python3
"""A project's actions (#5012): `.github/ci/check.py --test plugins/tasks/lib/action_store_test.py`. An action is added,
listed, changed, removed and put back; a run's output is in its log and its end in its state and the signal; one that
asks runs only with the user's word, whoever starts it; the builds of before are moved in once, with nothing lost; a
Claude action's session is its task's."""

import json
import os
import pty
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import handoff_test  # noqa: E402
import work_test  # noqa: E402


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        # A bus's command that writes down what it was given: no bus here (no XDG_RUNTIME_DIR)
        self.told = self.home / "told"
        bus = self.home / "signals"
        bus.write_text(f'#!/bin/bash\nprintf "%s\\n" "$4" >> {self.told}\n')
        bus.chmod(0o755)
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), NIGHTDRIVE_BUILD_NO_UNIT="1",
                        NIGHTDRIVE_SIGNALS=str(bus), GIT_CONFIG_GLOBAL="/dev/null")
        self.site = self.home / "site"
        self.site.mkdir()
        self.ok("list-new", "Website")
        self.ok("folder", "Website", str(self.site))
        self.config = self.home / "tasks-config"
        self.state = self.home / "state/nightdrive/tasks"

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, **env):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv, **env):
        p = self.run_cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def refused(self, words, *argv, **env):
        p = self.run_cli(*argv, **env)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn(words, p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def rows(self):
        return self.ok("action", "website")["actions"]

    def ended(self, name):
        for _ in range(100):
            r = next(r for r in self.rows() if r["name"] == name)
            if r["last"] and not r["running"]:
                return r
            time.sleep(0.1)
        self.fail("the action didn't end")

    def signals(self, n):
        """The n signals of the actions' ends, each as its data (sent last, after the state is written)"""
        for _ in range(100):
            got = [json.loads(x) for x in self.told.read_text().splitlines()] if self.told.exists() else []
            if len(got) >= n:
                return got
            time.sleep(0.1)
        self.fail("no signal")

    def add(self, name, *more):
        return self.ok("action", "website", "--add", name, *more)

    def test_added_and_listed(self):
        self.assertEqual(self.rows(), [])
        self.add("Staging", "--cmd", "echo hi", "--group", "Publish", "--icon", "globe")
        r, = self.rows()
        self.assertEqual((r["name"], r["kind"], r["command"], r["group"], r["icon"], r["project"], r["dir"],
                          r["confirm"], r["last"], r["running"]),
                         ("Staging", "command", "echo hi", "Publish", "globe", "Website", str(self.site), False, None,
                          None))
        self.assertEqual([x["name"] for x in self.ok("action")["actions"]], ["Staging"])
        self.assertIn("Staging  not run yet", self.run_cli("action", "Website").stdout)

    def test_what_may_not_be_added(self):
        self.add("Staging", "--cmd", "true")
        self.refused("already", "action", "website", "--add", "staging", "--cmd", "true")
        self.refused("needs its command", "action", "website", "--add", "X")
        self.refused("either a command", "action", "website", "--add", "X", "--cmd", "a", "--ask", "b")
        self.refused("No such folder", "action", "website", "--add", "X", "--cmd", "a", "--dir", "nowhere")
        self.refused("Lucide", "action", "website", "--add", "X", "--cmd", "a", "--icon", "A b")
        self.refused("No list", "action", "nothing", "--add", "X", "--cmd", "a")
        self.assertEqual(len(self.rows()), 1)

    def test_a_good_run(self):
        self.add("Staging", "--cmd", "echo hi; pwd")
        self.ok("action", "website", "--run", "staging")
        r = self.ended("Staging")
        self.assertEqual((r["last"]["ok"], r["last"]["code"]), (True, 0))
        self.assertIn(f"hi\n{self.site}\n", Path(r["log"]).read_text())
        self.assertIn("hi", self.run_cli("action", "website", "--log", "Staging").stdout)
        d, = self.signals(1)
        self.assertEqual((d["result"], d["title"], d["text"], d["project"], d["by"], d["id"]),
                         ("ok", "Staging done", "Website", "Website", "user", r["id"]))
        # Its output is its user's alone
        self.assertEqual((self.state / "actions").stat().st_mode & 0o077, 0)

    def test_a_failing_run(self):
        self.add("Staging", "--cmd", "echo no route >&2; exit 3")
        self.ok("action", "website", "--run", "Staging", CLAUDECODE="1")
        r = self.ended("Staging")
        self.assertEqual((r["last"]["ok"], r["last"]["code"], r["last"]["tail"]), (False, 3, "no route"))
        d, = self.signals(1)
        self.assertEqual((d["result"], d["code"], d["title"], d["text"], d["log"], d["by"]),
                         ("failed", 3, "Staging failed (exit 3)", "no route", r["log"], "claude"))
        self.assertFalse(d["seen"])
        self.assertIn("(exit 3)", self.run_cli("action", "website").stdout)

    def test_a_result(self):
        """What it printed is its result (#5050): --show-result, and --log gives it to the window"""
        a = self.add("List", "--cmd", "echo one; echo two", "--show-result")
        self.assertEqual((a["show_result"], a["printed"]), (True, False))
        self.ok("action", "website", "--run", "List")
        self.assertTrue(self.ended("List")["printed"])
        for args in (("website", "--log", "List"), ("--log", a["id"])):     # by its id alone, as a notification has it
            r = self.ok("action", *args)
            self.assertEqual((r["output"], r["cut"], r["project"], r["last"]["ok"]), ("one\ntwo", False, "Website", True))
        self.refused("Which project", "action", "--log", "List")
        # One just started hasn't begun its log: the last run's isn't shown as its own
        path = self.state / "actions.json"
        every = json.loads(path.read_text())
        every[a["id"]]["running"] = {"at": datetime.now(timezone.utc).isoformat(), "pid": 0}
        path.write_text(json.dumps(every))
        self.assertEqual(self.ok("action", "--log", a["id"])["output"], "")
        # Nothing to show of one in a terminal, nor of Claude's: the setting goes
        self.assertFalse(self.ok("action", "website", "--edit", "List", "--terminal")["show_result"])
        self.refused("has its result there", "action", "website", "--edit", "List", "--show-result")
        self.ok("action", "website", "--edit", "List", "--no-terminal", "--show-result")
        self.assertFalse(self.ok("action", "website", "--edit", "List", "--ask", "Look")["show_result"])
        self.refused("on its task", "action", "website", "--edit", "List", "--show-result")
        self.ok("action", "website", "--remove", "List")
        self.refused("has been removed", "action", "--log", a["id"])

    def test_the_users_own_commands_are_found(self):
        mine = self.home / ".local/bin"
        mine.mkdir(parents=True)
        (mine / "publish").write_text("#!/bin/bash\necho published\n")
        (mine / "publish").chmod(0o755)
        self.add("Staging", "--cmd", "publish")
        self.ok("action", "website", "--run", "Staging", PATH="/usr/local/bin:/usr/bin")
        self.assertTrue(self.ended("Staging")["last"]["ok"])

    def test_a_run_in_a_folder_of_its_own(self):
        (self.site / "web").mkdir()
        self.add("Staging", "--cmd", "pwd", "--dir", "web")
        self.ok("action", "website", "--run", "Staging")
        self.assertIn(f"\n{self.site}/web\n", Path(self.ended("Staging")["log"]).read_text())

    def test_a_folder_is_needed(self):
        self.ok("list-new", "Loose")
        self.ok("action", "loose", "--add", "X", "--cmd", "true")
        self.refused("no folder", "action", "loose", "--run", "X")
        self.ok("action", "loose", "--edit", "X", "--dir", str(self.home))
        self.ok("action", "loose", "--run", "X")

    def test_one_run_at_a_time(self):
        self.add("Staging", "--cmd", "sleep 30")
        self.ok("action", "website", "--run", "Staging")
        for _ in range(100):
            r, = self.rows()
            if r["running"] and r["running"]["pid"]:
                break
            time.sleep(0.1)
        self.refused("already running", "action", "website", "--run", "Staging")
        self.refused("runs now", "action", "website", "--remove", "Staging")
        os.kill(r["running"]["pid"], 9)         # as a power cut: no end written
        r = self.ended("Staging")
        self.assertEqual((r["last"]["ok"], r["last"]["lost"]), (False, True))
        self.ok("action", "website", "--edit", "Staging", "--cmd", "true")
        self.ok("action", "website", "--run", "Staging")
        for _ in range(100):
            r, = self.rows()
            if r["last"] and r["last"]["ok"]:
                break
            time.sleep(0.1)
        self.assertTrue(r["last"]["ok"])

    def test_in_a_terminal(self):
        terminal = self.home / "terminal"
        terminal.write_text('#!/bin/bash\nwhile [[ $1 != -- ]]; do shift; done; shift; "$@" > "$HOME/screen"\n')
        terminal.chmod(0o755)
        self.add("Ask me", "--cmd", "echo on the screen; exit 2", "--terminal")
        self.ok("action", "website", "--run", "Ask me", NIGHTDRIVE_TASKS_ACTION_TERMINAL=str(terminal))
        r = self.ended("Ask me")
        self.assertEqual((r["last"]["code"], r["log"]), (2, ""))
        self.assertIn("on the screen", (self.home / "screen").read_text())

    def test_changed_removed_and_put_back(self):
        first = self.add("Staging", "--cmd", "one", "--group", "Publish", "--confirm")
        second = self.ok("action", "website", "--edit", "staging", "--name", "To staging", "--cmd", "two",
                         "--group", "")
        r, = self.rows()
        self.assertEqual((r["id"], r["name"], r["command"], r["group"], r["confirm"]),
                         (first["id"], "To staging", "two", "", True))
        self.refused("changed since", "action", "--undo", first["undo"])     # the add, changed after it
        self.ok("action", "--undo", second["undo"])
        self.assertEqual(self.rows()[0]["command"], "one")
        gone = self.ok("action", "website", "--remove", "Staging")
        self.assertEqual(self.rows(), [])
        self.ok("action", "--undo", gone["undo"])
        self.assertEqual((self.rows()[0]["name"], self.rows()[0]["confirm"]), ("Staging", True))
        self.ok("action", "--undo", first["undo"])
        self.assertEqual(self.rows(), [])
        self.refused("isn't an action's undo", "action", "--undo", "{}")

    def test_a_renamed_project_keeps_its_own(self):
        self.add("Staging", "--cmd", "true")
        self.ok("list-rename", "Website", "Site")
        self.assertEqual(self.ok("action", "Site")["actions"][0]["project"], "Site")

    def test_one_that_asks(self):
        self.add("Production", "--cmd", "echo out", "--confirm")
        self.refused("--yes runs it", "action", "website", "--run", "Production")
        self.refused("--yes runs it", "action", "--json", "website", "--run", "Production")
        # Claude's shell can't give the user's word, nor take the question away
        for argv in (("--run", "Production"), ("--run", "Production", "--yes")):
            self.refused("tasks_action_run", "action", "website", *argv, CLAUDECODE="1")
        self.refused("only the user", "action", "website", "--edit", "Production", "--no-confirm", CLAUDECODE="1")
        self.refused("only the user", "action", "website", "--remove", "Production", CLAUDECODE="1")
        kept = next(a for a in json.loads((self.config / "actions.json").read_text())["actions"])
        forged = json.dumps({"was": dict(kept, confirm=False), "now": kept, "at": 0})
        self.refused("only the user", "action", "--undo", forged, CLAUDECODE="1")
        self.assertIsNone(self.rows()[0]["last"])
        self.ok("action", "website", "--run", "Production", "--yes")
        self.assertTrue(self.ended("Production")["last"]["ok"])

    def test_one_changed_under_the_windows_question(self):
        self.ok("action", "Website", "--add", "Deploy", "--cmd", "echo staging")
        shown = json.dumps({"Runs": "echo staging", "In": str(self.site)})
        self.ok("action", "Website", "--run", "Deploy", "--shown=" + shown)
        self.ok("action", "Website", "--edit", "Deploy", "--cmd", "echo production")
        self.refused("changed meanwhile", "action", "Website", "--run", "Deploy", "--yes", "--shown=" + shown)

    def test_the_terminal_is_asked(self):
        self.add("Production", "--cmd", "echo out", "--confirm")
        for answer, code in ((b"\n", 1), (b"n\n", 1), (b"y\n", 0)):
            ours, theirs = pty.openpty()
            p = subprocess.Popen([sys.executable, str(HERE / "cli.py"), "action", "website", "--run", "Production"],
                                 stdin=theirs, stdout=theirs, stderr=theirs, env=self.env)
            os.close(theirs)
            os.write(ours, answer)
            self.assertEqual(p.wait(timeout=30), code, answer)
            os.close(ours)
        self.ended("Production")

    def test_claudes_card(self):
        self.add("Production", "--cmd", "echo out", "--confirm")
        mcp = {"NIGHTDRIVE_MCP": "1", "CLAUDECODE": "1"}
        run = ("action", "website", "--yes", "--run", "production")
        card = self.ok("action", "website", "--card", "--run", "production", **mcp)
        self.assertEqual(card, {"Project": "Website", "Action": "Production", "Runs": "echo out", "In": str(self.site)})
        # Changed under the card: what was allowed isn't what would run
        self.ok("action", "website", "--edit", "Production", "--cmd", "echo else")
        self.refused("changed meanwhile", *run, NIGHTDRIVE_MCP_CARD=json.dumps(card), **mcp)
        card = self.ok("action", "website", "--card", "--run", "production", **mcp)
        self.ok(*run, NIGHTDRIVE_MCP_CARD=json.dumps(card), **mcp)
        self.ended("Production")
        self.assertEqual(self.signals(1)[0]["by"], "claude")

    def test_what_claudes_change_asks(self):
        def asks(*argv):
            return self.run_cli("action", "website", "--asks", *argv).stdout.strip()
        self.assertEqual(asks("--cmd", "true", "--set", "Production"), "yes")
        self.ok("action", "website", "--cmd", "true", "--confirm", "--set", "Production")
        self.assertEqual(asks("--group", "Site", "--icon", "globe", "--set", "production"), "no")
        for argv in (("--cmd", "false"), ("--no-confirm",), ("--name", "Staging"), ("--dir", str(self.home)),
                     ("--terminal",), ("--ask", "Publish it")):
            self.assertEqual(asks(*argv, "--set", "production"), "yes", argv)
        card = self.ok("action", "website", "--card", "--cmd", "false", "--no-confirm", "--set", "production")
        self.assertEqual((card["Runs"], card["Was"], card["Asks first"], card["Change"]),
                         ("false", "true", "no longer", "Production changed"))
        self.ok("action", "website", "--group", "Site", "--set", "production")
        r, = self.rows()
        self.assertEqual((r["group"], r["command"], r["confirm"]), ("Site", "true", True))

    def test_a_broken_file_stays(self):
        self.add("Staging", "--cmd", "true")
        f = self.config / "actions.json"
        f.write_text("{oops")
        self.assertEqual(self.rows(), [])
        self.refused("broken", "action", "website", "--add", "X", "--cmd", "true")
        self.assertEqual(f.read_text(), "{oops")

    def test_what_isnt_known_stays(self):
        self.add("Staging", "--cmd", "true")
        f = self.config / "actions.json"
        data = json.loads(f.read_text())
        odd = [{"kind": "later", "id": "zz"}, {"kind": "command", "name": "by hand"}]
        f.write_text(json.dumps(dict(data, actions=[odd[0], *data["actions"], odd[1]])))
        done = self.ok("action", "website", "--edit", "Staging", "--group", "G")
        self.ok("action", "--undo", done["undo"])
        self.ok("action", "website", "--remove", "Staging")
        self.assertEqual(json.loads(f.read_text())["actions"], odd)
        f.write_text('{"actions": {}}')
        self.refused("broken", "action", "website", "--add", "X", "--cmd", "true")

    # The builds

    def old_builds(self):
        """builds.json as it was before #5012, its repo in the project's folder"""
        subprocess.run(["git", "init", "-q", str(self.site)], check=True, env=self.env)
        self.config.mkdir(exist_ok=True)
        (self.config / "builds.json").write_text(json.dumps({
            str(self.site): {"name": "TestFlight", "command": "echo 'build number: 7'", "log": ""},
            "/gone": {"name": "Old", "command": "true", "log": "/tmp/old.log"}, "odd": "entry"}))

    def test_the_builds_are_moved_in_once(self):
        self.old_builds()
        before = (self.config / "builds.json").read_text()
        r, = self.rows()
        self.assertEqual((r["name"], r["kind"], r["command"], r["new"], r["checkout"], r["repo"]),
                         ("TestFlight", "build", "echo 'build number: 7'", [], str(self.site), "site"))
        self.rows()
        self.assertEqual([b["name"] for b in self.ok("build")["builds"]], ["TestFlight", "Old"])
        self.assertEqual(self.ok("build", "gone")["log"], "/tmp/old.log")
        # One removed doesn't come back, and the old file stays as it was
        self.ok("action", "website", "--remove", "TestFlight")
        self.assertEqual(self.rows(), [])
        self.assertEqual([b["name"] for b in self.ok("build")["builds"]], ["Old"])
        self.assertEqual((self.config / "builds.json").read_text(), before)

    def test_a_build_is_set_over_the_old_one(self):
        self.old_builds()
        self.ok("build", "--set", "--cmd", "false", "site")     # the first command of all: its move comes first
        r, = self.rows()
        self.assertEqual((r["name"], r["command"]), ("TestFlight", "false"))

    def test_a_build_run_as_an_action(self):
        self.old_builds()
        self.ok("add", "--list", "Website", "Share sheet")
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "landed.json").write_text(json.dumps({"1": [{
            "checkout": str(self.site), "base": "main", "before": "a", "head": "b", "commits": [],
            "at": "2020-12-03T21:49:23", "unlanded": ""}]}))
        self.assertIn("1 new", self.run_cli("action", "website").stdout)
        self.assertEqual(self.ok("action", "website", "--card", "--run", "testflight")["Takes in"], "#1")
        self.ok("action", "website", "--run", "testflight")
        r = self.ended("TestFlight")
        self.assertEqual((r["last"]["ok"], r["last"]["number"], r["last"]["tasks"], r["new"]), (True, "7", [1], []))
        self.assertIn("TestFlight build 7", self.ok("show", "1")["note"])
        d, = self.signals(1)
        self.assertEqual((d["kind"], d["title"], d["text"], d["id"]), ("build", "TestFlight 7 done", "#1 · site", r["id"]))

    def test_two_builds_called_alike(self):
        self.old_builds()
        sub = self.site / "ios"
        subprocess.run(["git", "init", "-q", str(sub)], check=True, env=self.env)
        self.ok("build", "--set", "--name", "TestFlight", "--cmd", "true", str(sub))
        (self.state).mkdir(parents=True, exist_ok=True)
        (self.state / "landed.json").write_text(json.dumps({"1": [{
            "checkout": str(sub), "base": "main", "before": "a", "head": "b", "commits": [],
            "at": "2020-12-03T21:49:23", "unlanded": ""}]}))
        self.ok("add", "--list", "Website", "Share sheet")
        a, b = self.rows()
        self.refused("give its id", "action", "website", "--edit", "TestFlight", "--confirm")
        self.ok("action", "website", "--edit", b["id"], "--confirm")
        self.assertEqual([r["confirm"] for r in self.rows()], [False, True])

    def test_a_build_that_asks(self):
        self.old_builds()
        self.ok("action", "website", "--edit", "TestFlight", "--confirm")
        self.refused("--yes runs it", "build", "--start", "site")
        self.ok("build", "--start", "--yes", "site")
        self.assertTrue(self.ended("TestFlight")["last"]["ok"])


class Claude(unittest.TestCase):
    """A Claude action, with handoff_test's fake Claude Code"""
    setUp, tearDown, tasks, fake_claude, calls, until, project, fakes, ended, events = (
        getattr(handoff_test.Handoff, n) for n in ("setUp", "tearDown", "tasks", "fake_claude", "calls", "until",
                                                   "project", "fakes", "ended", "events"))

    def row(self):
        return self.tasks("action", "--json", "Nightdrive")["actions"][0]

    def test_its_session_is_a_tasks(self):
        self.project()
        log = self.fakes()
        self.tasks("action", "Nightdrive", "--add", "To staging", "--ask", "- publish to staging\n- check the page")
        self.assertEqual((self.row()["kind"], self.row()["number"]), ("claude", 0))
        r = self.tasks("action", "--json", "Nightdrive", "--run", "To staging")
        n, sid = r["number"], r["session"]
        task = self.tasks("show", "--json", str(n))
        self.assertEqual((task["title"], task["note"], task["list"]),
                         ("To staging", "- publish to staging\n- check the page", "Nightdrive"))
        first = self.calls(log, 1)[0]
        self.assertEqual(first["cwd"], r["dir"])        # the project's folder itself, no worktree
        self.assertIn("- check the page", first["argv"][-1])
        self.assertIn('the project\'s action "To staging"', first["argv"][-1])
        self.ended(sid, 1)
        # Open still: the same task and session again
        again = self.tasks("action", "--json", "Nightdrive", "--run", "To staging")
        self.assertEqual((again["number"], again["session"]), (n, sid))
        self.assertTrue(self.calls(log, 2)[1]["argv"][-1].startswith('Run the action "To staging" again'))
        self.ended(sid, 2)
        # Done: a task of its own for the next
        self.tasks("done", "--anyway", str(n))
        self.assertNotEqual(self.tasks("action", "--json", "Nightdrive", "--run", "To staging")["number"], n)

    def test_a_new_one_is_planned_on_a_task(self):
        self.project()
        log = self.fakes()
        r = self.tasks("action", "--json", "Nightdrive", "--new")
        task = self.tasks("show", "--json", str(r["number"]))
        self.assertEqual((task["title"], task["list"], task["session"]), ("New action", "Nightdrive", r["session"]))
        first = self.calls(log, 1)[0]
        self.assertIn("tasks_action_set tool (project: Nightdrive)", first["argv"][-1])
        self.assertIn(f"You work in {first['cwd']}, the project's", first["argv"][-1])
        # One without a folder: no task is left behind
        self.tasks("list-new", "Loose")
        self.assertIn("has no folder", self.tasks("action", "Loose", "--new", ok=False).stderr)
        self.assertEqual(self.tasks("list", "--json", "--list", "Loose")["tasks"], [])

    def test_a_start_that_fails_leaves_no_task(self):
        self.project()
        self.fakes()
        self.tasks("action", "Nightdrive", "--add", "X", "--ask", "Do it")
        before = [t["number"] for t in self.tasks("list", "--json")["tasks"]]
        code = ("import sys, runs\ndef no(*a, **k): raise ValueError(\"Claude couldn't start\")\nruns.launch = no\n"
                "import cli\ncli.main(sys.argv[1:])")
        for _ in range(2):
            p = subprocess.run([sys.executable, "-c", code, "action", "Nightdrive", "--run", "X"], cwd=HERE,
                               env=self.env, capture_output=True, text=True)
            self.assertIn("Claude couldn't start", p.stderr)
        self.assertEqual([t["number"] for t in self.tasks("list", "--json")["tasks"]], before)

    def test_its_folder_changed(self):
        self.project()
        log = self.fakes()
        self.tasks("action", "Nightdrive", "--add", "X", "--ask", "Do it")
        r = self.tasks("action", "--json", "Nightdrive", "--run", "X")
        self.calls(log, 1)
        self.ended(r["session"], 1)
        self.tasks("action", "Nightdrive", "--edit", "X", "--dir", str(self.home))
        self.assertIn("mark that done", self.tasks("action", "Nightdrive", "--run", "X", ok=False).stderr)
        self.tasks("done", "--anyway", str(r["number"]))
        self.tasks("action", "Nightdrive", "--run", "X")
        self.assertEqual(self.calls(log, 2)[1]["cwd"], str(self.home))

    def test_one_run_though_its_task_is_done(self):
        self.project()
        log = self.fakes()
        work_test.turns_end(self.home, 0)
        self.tasks("action", "Nightdrive", "--add", "X", "--ask", "Do it")
        r = self.tasks("action", "--json", "Nightdrive", "--run", "X")
        self.calls(log, 1)
        self.tasks("trash", str(r["number"]))
        self.assertIn("already running", self.tasks("action", "Nightdrive", "--run", "X", ok=False).stderr)

    def test_one_that_asks_isnt_run_through_its_task(self):
        self.project()
        log = self.fakes()
        self.tasks("action", "Nightdrive", "--add", "X", "--ask", "Deploy", "--confirm")
        r = self.tasks("action", "--json", "Nightdrive", "--run", "X", "--yes")
        n = str(r["number"])
        self.calls(log, 1)
        self.ended(r["session"], 1)
        # Claude's tool asks on its card every time, not once for the project; its shell can't
        self.assertEqual(self.tasks("asks", n).strip(), "yes")
        self.assertIn("first", self.tasks("asks", "1"))
        self.env["CLAUDECODE"] = "1"
        for argv in (("start", n), ("run", n), ("message", n, "again"), ("say", n, "again")):
            self.assertIn("asks the user first", self.tasks(*argv, ok=False).stderr, argv)

    def test_no_run_no_task(self):
        self.fakes()
        self.tasks("list-new", "Loose")
        self.tasks("action", "Loose", "--add", "X", "--ask", "Do it")
        self.assertIn("no folder", self.tasks("action", "Loose", "--run", "X", ok=False).stderr)
        self.assertEqual(self.tasks("list", "--json", "--list", "Loose")["tasks"], [])


if __name__ == "__main__":
    unittest.main()
