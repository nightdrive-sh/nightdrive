#!/usr/bin/env python3
"""A task's run on a Claude account of its own (#3895, account.py): the one given, else the project's default, and
a session stays on the account it began on. A fake claude-accounts lists two; a fake Claude writes its transcript in
the account's folder, as Claude Code does."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Account(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"))
        self.feature = self.home / ".claude-feature"
        accounts = self.home / "claude-accounts"
        listed = json.dumps([{"name": "default", "dir": str(self.home / ".claude"), "default": True},
                             {"name": "feature", "dir": str(self.feature), "default": False}])
        accounts.write_text(f"#!/bin/sh\necho '{listed}'\n")
        accounts.chmod(accounts.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_CLAUDE_ACCOUNTS"] = str(accounts)
        self.log = self.home / "calls.jsonl"
        fake = self.home / "claude"
        fake.write_text(f"""#!{sys.executable}
import json, os, sys, pathlib
a = sys.argv[1:]
if a == ["--help"]:                 # system_prompt.knows_flag: no turn
    sys.exit()
conf = os.environ.get("CLAUDE_CONFIG_DIR")
sys.stdin.readline()                 # its prompt (turn.py writes it on stdin): one turn, then it ends
open({str(self.log)!r}, "a").write(json.dumps({{"argv": a, "conf": conf}}) + "\\n")
sid = a[a.index("--resume") + 1] if "--resume" in a else a[a.index("--session-id") + 1]
t = pathlib.Path(conf or os.path.join(os.environ["HOME"], ".claude"), "projects/-x", sid + ".jsonl")
t.parent.mkdir(parents=True, exist_ok=True)
t.open("a").write(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "ok"}}]}}}}) + "\\n")
print(json.dumps({{"type": "result", "result": "ok"}}), flush=True)
""")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_CLAUDE"] = str(fake)
        (self.home / "dotfiles").mkdir()
        self.tasks("add", "--list", "Nightdrive", "--", "Redesign Tasks")
        self.tasks("add", "--list", "Nightdrive", "--", "Thick rows")
        self.tasks("folder", "--worktree", "off", "Nightdrive", str(self.home / "dotfiles"))

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv, ok=True):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=30)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout) if "--json" in argv else p.stdout
        return p

    def calls(self, n):
        for _ in range(100):
            # Only the rows written whole, as work_test's calls (#6167)
            rows = [json.loads(l) for l in self.log.read_text().rpartition("\n")[0].splitlines()] if self.log.exists() else []
            if len(rows) >= n:
                return rows
            time.sleep(0.1)
        self.fail(f"Claude was called {len(rows)} times, not {n}")

    def test_given_account_and_kept_after(self):
        out = self.tasks("start", "--json", "--account", "feature", "1")
        self.assertEqual(out["account"], "feature")
        self.assertEqual(self.calls(1)[0]["conf"], str(self.feature))
        self.until_ended(out["session"])
        # A reply, with nothing picked: the same account, resumed from its transcript there
        self.tasks("say", "--json", "1", "Go on")
        second = self.calls(2)[1]
        self.assertEqual(second["conf"], str(self.feature))
        self.assertIn("--resume", second["argv"])
        self.until_ended(out["session"])
        # Another account for a session begun on this one: refused, Claude Code wouldn't find it there
        p = self.tasks("start", "--account", "default", "1", ok=False)
        self.assertIn("feature account", p.stderr)
        self.assertIn("No Claude account", self.tasks("start", "--account", "nope", "2", ok=False).stderr)

    def test_project_default(self):
        self.assertIn("No Claude account", self.tasks("folder", "--account", "nope", "Nightdrive", ok=False).stderr)
        shown = self.tasks("folder", "--json", "--account", "feature", "Nightdrive")
        self.assertEqual((shown["account"], shown["accounts"]), ("feature", ["default", "feature"]))
        self.assertTrue((self.home / "tasks").glob("*/claude-account"))     # in the list's folder: the Hub syncs it
        out = self.tasks("start", "--json", "1")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("feature", str(self.feature)))
        # Given beats the project's; the default account runs without CLAUDE_CONFIG_DIR
        out = self.tasks("start", "--json", "--account", "default", "2")
        self.assertEqual((out["account"], self.calls(2)[1]["conf"]), ("default", None))
        self.assertEqual(self.tasks("folder", "--json", "--account", "", "Nightdrive")["account"], "")

    def test_caller_account_without_a_default(self):
        self.env["CLAUDE_CONFIG_DIR"] = str(self.feature)     # tasks_run from a session on the other account
        out = self.tasks("run", "--json", "1")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("feature", str(self.feature)))

    def test_project_manager(self):
        # #3939: a new PM on the project's default, shown before it has a session; one begun stays on its own
        self.tasks("folder", "--account", "feature", "Nightdrive")
        shown = self.tasks("pm", "--json", "show", "Nightdrive")
        self.assertEqual((shown["session"], shown["account"], shown["accounts"]), ("", "feature", ["default", "feature"]))
        out = self.tasks("pm", "--json", "say", "Nightdrive", "Hi")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("feature", str(self.feature)))
        self.until_ended(out["session"])
        self.tasks("folder", "--account", "default", "Nightdrive")
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["account"], "feature")
        self.env["CLAUDE_CONFIG_DIR"] = str(self.home / ".claude")     # a task's report from the other account
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.tasks("pm", "message", "Nightdrive", "Done")
        second = self.calls(2)[1]
        self.assertEqual(second["conf"], str(self.feature))
        self.assertIn("--resume", second["argv"])
        self.until_ended(out["session"])
        del self.env["NIGHTDRIVE_TASK"], self.env["CLAUDE_CONFIG_DIR"]
        self.assertIn("feature account", self.tasks("pm", "say", "--account", "default", "Nightdrive", "x",
                                                    ok=False).stderr)

    def turn_feature_off(self):
        listed = json.dumps([{"name": "default", "dir": str(self.home / ".claude"), "default": True, "off": False},
                             {"name": "feature", "dir": str(self.feature), "default": False, "off": True}])
        (self.home / "claude-accounts").write_text(f"#!/bin/sh\necho '{listed}'\n")

    def test_turned_off(self):
        # #5230: an account turned off isn't offered, and one given or set as the project's default falls back to the
        # default with a quiet note, not an error
        self.tasks("folder", "--account", "feature", "Nightdrive")
        self.turn_feature_off()
        shown = self.tasks("folder", "--json", "Nightdrive")
        self.assertEqual((shown["account"], shown["accounts"]), ("", ["default"]))
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["accounts"], ["default"])
        out = self.tasks("start", "--json", "--account", "feature", "1")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("default", None))
        self.assertIn("feature account is off", out["note"])
        self.until_ended(out["session"])
        out = self.tasks("start", "--json", "2")      # the project's default is off
        self.assertEqual((out["account"], self.calls(2)[1]["conf"]), ("default", None))
        self.assertIn("feature account is off", out["note"])
        self.until_ended(out["session"])
        # a later turn says nothing: it goes on where it began
        self.assertNotIn("note", self.tasks("say", "--json", "2", "Go on"))
        self.assertIn("is off", self.tasks("folder", "--account", "feature", "Nightdrive", ok=False).stderr)

    def test_caller_on_an_account_turned_off(self):
        self.turn_feature_off()
        self.env["CLAUDE_CONFIG_DIR"] = str(self.feature)     # a session still on it
        out = self.tasks("run", "--json", "1")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("default", None))

    def test_project_manager_picked(self):
        # The account picked in the empty pane beats the project's default
        self.tasks("folder", "--account", "feature", "Nightdrive")
        out = self.tasks("pm", "--json", "--account", "default", "start", "Nightdrive")
        self.assertEqual((out["account"], self.calls(1)[0]["conf"]), ("default", None))
        self.until_ended(out["session"])
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["account"], "default")

    def test_shared_projects_folder(self):
        # #3943: ~/.claude-feature/projects a link to ~/.claude/projects, so a feature session's transcript is found
        # under ~/.claude first: the account it was started on still says feature
        (self.home / ".claude/projects").mkdir(parents=True)
        self.feature.mkdir()
        (self.feature / "projects").symlink_to(self.home / ".claude/projects")
        out = self.tasks("pm", "--json", "--account", "feature", "start", "Nightdrive")
        self.until_ended(out["session"])
        self.assertTrue((self.home / ".claude/projects/-x" / f"{out['session']}.jsonl").is_file())
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["account"], "feature")
        # The default account finds the conversation too: no refusal, and it goes on there
        out = self.tasks("pm", "--json", "say", "--account", "default", "Nightdrive", "Go on")
        self.assertEqual((out["account"], self.calls(2)[1]["conf"]), ("default", None))
        self.until_ended(out["session"])
        # A session Tasks didn't start: the account with its session-env, not the path's
        sid = "0e5a1e55-0000-4000-8000-000000000000"
        path = self.home / ".claude/projects/-x" / f"{sid}.jsonl"
        path.write_text("")
        (self.feature / "session-env" / sid).mkdir(parents=True)
        code = f"import account; print(account.name_of(account.of_session({sid!r}, {str(path)!r})))"
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env, cwd=HERE,
                           timeout=30)
        self.assertEqual(p.stdout.strip(), "feature", p.stderr)

    def test_session_on_an_account_turned_off(self):
        # #5230's review: a run begun on feature, then feature turned off: where the default finds the conversation
        # (a shared projects folder) its next turn goes on there, with the note; where none does, it stays
        (self.home / ".claude/projects").mkdir(parents=True)
        self.feature.mkdir()
        (self.feature / "projects").symlink_to(self.home / ".claude/projects")
        out = self.tasks("start", "--json", "--account", "feature", "1")
        self.until_ended(out["session"])
        self.turn_feature_off()
        out = self.tasks("say", "--json", "1", "Go on")
        self.assertEqual((out["account"], self.calls(2)[1]["conf"]), ("default", None))
        self.assertIn("feature account is off", out["note"])
        self.until_ended(out["session"])
        self.assertNotIn("note", self.tasks("say", "--json", "1", "More"))     # moved for good: nothing passed over
        self.until_ended(out["session"])

    def test_session_on_an_account_turned_off_alone(self):
        out = self.tasks("start", "--json", "--account", "feature", "1")
        self.until_ended(out["session"])
        self.turn_feature_off()
        out = self.tasks("say", "--json", "1", "Go on")     # its own projects folder: only there can it go on
        self.assertEqual((out["account"], self.calls(2)[1]["conf"]), ("feature", str(self.feature)))
        self.until_ended(out["session"])

    def until_ended(self, sid):
        for _ in range(100):
            r = self.tasks("runs", "--json").get(sid)
            if r and r.get("status") and not r.get("running"):
                return
            time.sleep(0.1)
        self.fail("The turn never ended")


if __name__ == "__main__":
    unittest.main()
