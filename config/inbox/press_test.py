#!/usr/bin/env python3
"""Tests for the window's side of nightdrive inbox (#3178): list's sender lines and --search (query.py), and press
(press.py): a run button only with --yes, in its folder, its output in a log; a task in Tasks opened there (#3878), else at task_url, without one copied."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE / "cli.py"
SID = "4ff6a8b3-7364-4eef-8dc2-9dcbb23180a7"


class PressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.project = self.home / "Projects" / "coldstart"
        self.project.mkdir(parents=True)
        sessions = self.home / ".claude" / "sessions"
        sessions.mkdir(parents=True)
        (sessions / "1.json").write_text(json.dumps({"sessionId": SID, "cwd": str(self.project), "name": "#77 Shots"}))
        # Stand-ins for xdg-open and wl-copy: they write down what they were given
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for name in ("xdg-open", "wl-copy"):
            tool = self.bin / name
            tool.write_text(f'#!/bin/sh\necho "$@" > "{self.home}/{name}.out"\n')
            tool.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def jcli(self, *args, session=SID, ok=True):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin"}
        if session:
            env["CLAUDE_CODE_SESSION_ID"] = session
        p = subprocess.run([sys.executable, "-I", str(CLI), *args, "--json"], capture_output=True, text=True,
                           env=env, cwd=self.project)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def wait_for(self, path):
        for _ in range(50):
            if path.exists() and path.read_text().strip():
                return path.read_text().strip()
            time.sleep(0.05)
        self.fail(f"{path} never came")

    def test_sender_lines_and_search(self):
        a = self.jcli("post", "Shots ready", "--body", "The **bridge** level")["id"]
        b = self.jcli("post", "Transcribed", "--app", "Recorder", session=None)["id"]
        listed = self.jcli("list")
        rows = {m["id"]: m for m in listed["messages"]}
        self.assertEqual(rows[a]["sender"]["short"], "#77 Shots")
        self.assertEqual((rows[b]["sender"]["short"], rows[b]["sender"]["kind"]), ("Recorder", "app"))
        found = self.jcli("list", "--search", "BRIDGE level")
        self.assertEqual([m["id"] for m in found["messages"]], [a])
        self.assertEqual(self.jcli("list", "--search", "#77")["total"], 1)
        self.assertEqual(self.jcli("list", "--search", "nowhere")["total"], 0)

    def test_run_needs_yes_and_runs_in_its_folder(self):
        mid = self.jcli("post", "Build", "--action", "run", "Where", "sh -c 'pwd > where.txt'")["id"]
        err = self.jcli("press", mid, "0", ok=False)
        self.assertIn("--yes", err)
        self.assertFalse((self.project / "where.txt").exists(), "nothing ran without --yes")
        done = self.jcli("press", mid, "0", "--yes")
        self.assertEqual(done["dir"], str(self.project))
        self.assertEqual(self.wait_for(self.project / "where.txt"), str(self.project))
        self.assertTrue(Path(done["log"]).parent.is_dir())

    def test_a_relative_command_is_its_folders(self):
        script = self.project / "game" / "run.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\npwd > where.txt\n")
        script.chmod(0o755)
        mid = self.jcli("post", "Game", "--dir", str(script.parent), "--action", "run", "Go", "./run.sh",
                        "--action", "run", "Gone", "./gone.sh")["id"]
        self.jcli("press", mid, "0", "--yes")      # from the project's folder, which has no run.sh
        self.assertEqual(self.wait_for(script.parent / "where.txt"), str(script.parent))
        self.assertIn("./gone.sh: no such command", self.jcli("press", mid, "1", "--yes", ok=False))
        script.chmod(0o644)
        self.assertIn("./run.sh can't be run", self.jcli("press", mid, "0", "--yes", ok=False))

    def test_a_button_that_changed_since_it_was_seen(self):
        mid = self.jcli("post", "Build")["id"]
        rev = self.jcli("update", mid, "--action", "run", "Go", "touch first")["rev"]
        seen = json.dumps(self.jcli("show", mid)["actions"][0])
        self.jcli("revert", mid, str(rev))
        self.jcli("update", mid, "--action", "run", "Go", "touch second")
        self.assertIn("has changed", self.jcli("press", mid, "0", "--yes", "--seen", seen, ok=False))
        self.assertIn("as JSON", self.jcli("press", mid, "0", "--yes", "--seen", "Go", ok=False))
        now = self.jcli("show", mid)["actions"][0]
        self.assertIn("has changed", self.jcli("press", mid, "0", "--yes", "--seen",
                                               json.dumps({**now, "dir": "/tmp"}), ok=False))
        self.assertEqual(self.jcli("press", mid, "0", "--yes", "--seen", json.dumps(now))["ran"], ["touch", "second"])

    def test_unread_keeps_the_open_one(self):
        a, b, c = (self.jcli("post", t)["id"] for t in ("One", "Two", "Three"))
        self.jcli("read", a, b)
        self.assertEqual({m["id"] for m in self.jcli("list", "--unread", "--keep", a)["messages"]}, {a, c})
        self.jcli("archive", a)
        self.assertEqual([m["id"] for m in self.jcli("list", "--unread", "--keep", a)["messages"]], [c])

    def test_a_message_left_on_another_computer(self):
        # The Hub brings every computer's messages (#3513): its own buttons work there, a task and an address anywhere
        mid = self.jcli("post", "Build", "--action", "run", "Again", "true",
                        "--action", "url", "Open it", "https://example.com", "--task", "77")["id"]
        folder = self.home / ".local/share/nightdrive/inbox" / mid / "message.json"
        msg = json.loads(folder.read_text())
        folder.write_text(json.dumps({**msg, "host": "far-away-laptop"}))
        shown = self.jcli("show", mid)
        self.assertEqual(shown["elsewhere"], "far-away-laptop")
        self.assertTrue(shown["sender"]["short"].endswith(" · far-away-laptop"))
        self.assertIn("left on far-away-laptop", self.jcli("press", mid, "0", "--yes", ok=False))
        self.assertIn("left on far-away-laptop", self.jcli("press", mid, "session", ok=False))
        self.assertEqual(self.jcli("press", mid, "1")["opened"], "https://example.com")
        self.assertEqual(self.jcli("press", mid, "task")["copied"], "#77")
        self.assertEqual(self.jcli("show", self.jcli("post", "Here")["id"])["elsewhere"], "")

    def test_open_url_and_the_senders_task(self):
        mid = self.jcli("post", "Site", "--action", "url", "Open it", "https://example.com")["id"]
        self.assertEqual(self.jcli("press", mid, "0")["opened"], "https://example.com")
        self.assertEqual(self.wait_for(self.home / "xdg-open.out"), "https://example.com")
        self.assertEqual(self.jcli("press", mid, "task")["copied"], "#77", "no task_url: the number copied")
        conf = self.home / ".config" / "nightdrive"
        conf.mkdir(parents=True)
        (conf / "inbox.json").write_text(json.dumps({"task_url": "https://tasks.example/t/{n}"}))
        self.assertEqual(self.jcli("press", mid, "task")["opened"], "https://tasks.example/t/77")
        self.assertIn("no button 3", self.jcli("press", mid, "3", ok=False))
        # Tasks has #77 (#3878): its button opens it there, not at task_url
        tasks = self.bin / "tasks"
        tasks.write_text(f'#!/bin/sh\n[ "$1" = show ] && [ "$3" = 77 ] && exit 0\n'
                         f'[ "$1" = task ] && echo "$@" > "{self.home}/tasks.out" && exit 0\nexit 1\n')
        tasks.chmod(0o755)
        self.assertEqual(self.jcli("press", mid, "task")["opened"], "tasks task 77")
        self.assertEqual(self.wait_for(self.home / "tasks.out"), "task 77")
        other = self.jcli("post", "Plain", session=None)["id"]
        self.assertIn("isn't from a Claude session", self.jcli("press", other, "session", ok=False))

    def test_make_a_task_and_its_chip(self):
        # #3955: make opens Tasks' New task on the message; made keeps the number Tasks gives back, quietly, and
        # with --archive moves it out of the inbox; its chip then opens that task
        mid = self.jcli("post", "Shots ready", session=None)["id"]
        self.assertIn("isn't installed", self.jcli("press", mid, "make", ok=False))
        tasks = self.bin / "tasks"
        tasks.write_text(f'#!/bin/sh\n[ "$1" = show ] && exit 0\necho "$@" >> "{self.home}/tasks.out"\n')
        tasks.chmod(0o755)
        self.assertEqual(self.jcli("press", mid, "make")["kind"], "make")
        self.assertEqual(self.wait_for(self.home / "tasks.out"), f"new --inbox {mid}")
        self.assertIn("no task has been made", self.jcli("press", mid, "made", ok=False))
        self.jcli("read", mid)
        made = self.jcli("made", mid, "#4021")
        self.assertEqual((made["made"], bool(made["read"]), made["archived"]), (4021, True, False))
        self.assertIn("isn't a task number", self.jcli("made", mid, "soon", ok=False))
        self.assertEqual(self.jcli("press", mid, "made")["opened"], "tasks task 4021")
        self.assertTrue(self.jcli("made", mid, "4021", "--archive")["archived"])
        self.assertEqual(self.jcli("show", mid)["made"], 4021)


if __name__ == "__main__":
    unittest.main()
