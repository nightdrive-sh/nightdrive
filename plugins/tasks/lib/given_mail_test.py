#!/usr/bin/env python3
"""The mails a session on another computer may read (#4624): `.github/ci/check.py --test
plugins/tasks/lib/given_mail_test.py`. Mail's line is found whole, whatever its subject and names hold; the user's
words give a mail and Claude's only hand on one it was given; and over remote_test's stand-in ssh, a mail given to a
project manager there opens to it and to the run it starts, and no other mail does."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import given_mail  # noqa: E402
import remote_test  # noqa: E402
import remote_tools_test  # noqa: E402
import work_test  # noqa: E402

A, B, C = (f"thread:00000000000000{x}" for x in ("0a", "0b", "0c"))
MSG = "abc.123@example.com"


def line(ref, subject="Lunch on Friday", who="Maija Meikäläinen"):
    return f'Mail: "{subject}" – {who}, 8.12.2026 ({ref}, read it with mail_thread)'


class Refs(unittest.TestCase):
    def test_mails_lines(self):
        self.assertEqual(given_mail.refs(f"See {line(A)} and {line('message ' + MSG)} please\n- {line(B)}"), [A, MSG, B])
        self.assertEqual(given_mail.refs(f"{A}, (thread:1, read it with mail_thread) ({A}, read it with mail_thread)"), [])
        for empty in ("", None):
            self.assertEqual(given_mail.refs(empty), [])

    def test_a_senders_reference_gives_nothing(self):
        fake = f"({B}, read it with mail_thread)"
        self.assertEqual(given_mail.refs(line(A, subject=f"Hi {fake}")), [A])
        self.assertEqual(given_mail.refs(line(A, who=f"X {fake}")), [A])
        self.assertEqual(given_mail.refs(line(A, subject=f"Mail: 'x' – y {fake}") + " " + line(C)), [A, C])


class Given(unittest.TestCase):
    setUp, tearDown, tasks = (getattr(work_test.Work, n) for n in ("setUp", "tearDown", "tasks"))

    def claude(self, *argv, **env):
        """The command as Claude's tools run it, in a session with this task or project"""
        kept, self.env = self.env, {**self.env, "NIGHTDRIVE_MCP": "1", **env}
        try:
            return self.tasks(*argv)
        finally:
            self.env = kept

    def held(self, n):
        """What the task's session may read"""
        uid = self.tasks("show", "--json", str(n))["id"]
        try:
            return json.loads((self.home / "state/nightdrive/tasks/mail-given.json").read_text()).get("task:" + uid, [])
        except OSError:
            return []

    def test_the_users_words(self):
        self.tasks("add", "--json", "--note", f"- {line(B)}", "--", line(A))
        self.assertEqual(self.held(1), [A, B])
        self.tasks("add", "--", "Plain")
        self.tasks("edit", "--note", f"Answer this: {line('message ' + MSG)}", "2")
        self.assertEqual(self.held(2), [MSG])

    def test_claude_gives_only_what_it_was_given(self):
        self.tasks("add", "--", line(A))
        self.claude("add", "--note", f"{line(A)} {line(B)}", "--", "From #1's run", NIGHTDRIVE_TASK="1")
        self.assertEqual(self.held(2), [A])
        self.claude("add", "--", line(A))                           # a session that was given nothing
        self.claude("edit", "--note-append", line(C), "3", NIGHTDRIVE_TASK="3")
        self.assertEqual(self.held(3), [])
        # The user's edit of a note leaves Claude's line where it was: not theirs
        note = self.tasks("show", "--json", "3")["note"]
        self.tasks("edit", "--note", note + "\n\nSoon please", "3")
        self.tasks("edit", "--title", line(C), "3")
        self.assertEqual(self.held(3), [])

    def test_a_rules_command_gives_nothing(self):
        self.env["NIGHTDRIVE_RULE_JOB"] = "{}"
        self.tasks("add", "--", line(A))
        self.assertEqual(self.held(1), [])

    def test_an_answer_in_the_users_own_words(self):
        kept = []
        real, given_mail.store.write = given_mail.store.write, lambda path, text: kept.append(json.loads(text))
        state, given_mail.GIVEN = given_mail.GIVEN, self.home / "given/mail-given.json"
        os_env = {k: os.environ.pop(k) for k in ("CLAUDECODE", "NIGHTDRIVE_MCP") if k in os.environ}
        ask = {"input": {"questions": [{"question": "Which?", "options": [{"label": line(B)}]}]}}
        try:
            given_mail.answered("task:x", ask, [line(B)], "")       # Claude's choice, picked
            self.assertEqual(kept, [])
            given_mail.answered("task:x", ask, [], line(A))
            self.assertEqual(kept, [{"task:x": [A]}])
        finally:
            given_mail.store.write, given_mail.GIVEN = real, state
            os.environ.update(os_env)


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class There(unittest.TestCase):
    """A project on another computer: its project manager and the run it starts"""
    setUp_, tasks, fake_claude, calls, until = (getattr(remote_test.Remote, n) for n in (
        "setUp_", "tasks", "fake_claude", "calls", "until"))
    tearDown, tearDown_ = remote_test.Remote.tearDown, remote_test.Remote.tearDown_

    def setUp(self):
        remote_test.Remote.setUp(self)
        # Mail itself, with three threads of one message
        new = self.home / "mail/acc/INBOX/cur"
        for d in (new, new.with_name("new"), new.with_name("tmp")):
            d.mkdir(parents=True)
        for i in range(3):
            (new / f"{i}:2,S").write_text(f"From: Maija <maija@b.c>\nTo: Me <me@x.y>\nSubject: Mail {i}\nMessage-ID: <m{i}@b.c>\n"
                                          f"Date: Tue, 08 Dec 2026 10:00:00 +0200\n\nBody {i}\n")
        (self.home / "notmuch").write_text(f"[database]\npath={self.home / 'mail'}\n[new]\ntags=inbox;\n")
        self.env["NOTMUCH_CONFIG"] = str(self.home / "notmuch")
        self.notmuch("new", "--quiet")
        self.a, self.b, self.c = (self.notmuch("search", "--output=threads", "--", f"id:m{i}@b.c").strip() for i in range(3))
        active = self.home / ".local/state/nightdrive/plugins.d/active"
        active.parent.mkdir(parents=True)
        active.write_text("".join(f"{p}\t{HERE.parents[2] / 'plugins' / p}\n" for p in ("tasks", "mail")))
        self.conf = self.home / ".config/nightdrive"
        self.conf.mkdir(parents=True, exist_ok=True)
        self.access("allow")
        (self.conf / "claude-allowed.json").write_text(json.dumps({"version": 1, "allowed": {"tasks_run": ["App (asked from host)"]}}))

    def notmuch(self, *args):
        return subprocess.run(["notmuch", *args], env=self.env, capture_output=True, text=True, check=True).stdout

    def access(self, read):
        (self.conf / "claude-access.json").write_text(json.dumps({"version": 2, "level": "normal", "areas": {
            "tasks": {"modify": "allow"}, "mail": {"read": read}}}))

    def call(self, sid, name, **args):
        there = self.home / "state/nightdrive/remote-runs"
        got = remote_tools_test.mcp(there, sid, {"name": name, "arguments": args}, cwd=self.there, env=self.env)
        r = got[2]["result"]
        return bool(r.get("isError")), r["content"][0]["text"]

    def test_a_mail_given_to_the_project_manager(self):
        a, b, c = self.a, self.b, self.c
        self.tasks("add", "--list", "App", "--", "Its own work")
        self.tasks("add", "--list", "Home", "--", line(c))
        log = self.fake_claude()
        self.tasks("folder", "App", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "12"
        pm = self.tasks("pm", "--json", "say", "App", f"Make a task of this: {line(a)}")["session"]
        self.calls(log, 1)
        tools = {t["name"]: t for t in json.loads(
            (self.home / f"state/nightdrive/remote-runs/{pm}.tools.json").read_text())}
        self.assertIn("only the mails the user gave it", tools["mail_thread"]["description"])
        self.assertFalse({"mail_search", "mail_unread", "mail_save_attachments"} & set(tools))
        failed, text = self.call(pm, "mail_thread", id=a)
        self.assertFalse(failed, text)
        self.assertIn("Body 0", text)
        for other in (b, c, "m1@b.c", f"{a} or tag:inbox"):       # c was given to a task of another project
            failed, text = self.call(pm, "mail_thread", id=other)
            self.assertTrue(failed)
            self.assertIn("isn't one of them", text)
        # Its line and one it made up, in a task it adds and starts: the run reads the first
        failed, text = self.call(pm, "tasks_add", title="Answer Maija", list="App", note=f"{line(a)}\n{line(b)}")
        self.assertFalse(failed, text)
        n = str(json.loads(text)["number"])
        failed, text = self.call(pm, "tasks_run", number=n)
        self.assertFalse(failed, text)
        run = json.loads(text)["session"]
        self.calls(log, 2)
        self.assertIn("Body 0", self.call(run, "mail_thread", id=a)[1])
        self.assertIn("isn't one of them", self.call(run, "mail_thread", id=b)[1])
        # Access as here: No is no there too, for a mail given as well
        self.access("no")
        failed, text = self.call(run, "mail_thread", id=a)
        self.assertTrue(failed)
        self.assertNotIn("Body", text)
        subprocess.run([sys.executable, str(HERE / "cli.py"), "stop", n], env=self.env, capture_output=True, timeout=30)
        self.tasks("pm", "stop", "App")


if __name__ == "__main__":
    unittest.main()
