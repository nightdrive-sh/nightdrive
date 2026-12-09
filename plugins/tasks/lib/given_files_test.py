#!/usr/bin/env python3
"""What a session on another computer gets of this one (#4702): `.github/ci/check.py --test
plugins/tasks/lib/given_files_test.py`. Only a file the user gave goes to the host: not one named in a message the
host gives back, a tasks_message or a question's choice; a step's command runs there; and the user's once-only Allow
for a project counts for sessions here, not for another computer's."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import given_files  # noqa: E402
import remote_calls  # noqa: E402
import remote_test  # noqa: E402
import work_test  # noqa: E402


def image(path):
    return f"[Image: {path}]"


class Given(unittest.TestCase):
    """What the user's words give, and what Claude's only hand on"""
    setUp, tearDown, tasks = (getattr(work_test.Work, n) for n in ("setUp", "tearDown", "tasks"))

    def claude(self, *argv, **env):
        kept, self.env = self.env, {**self.env, "NIGHTDRIVE_MCP": "1", **env}
        try:
            return self.tasks(*argv)
        finally:
            self.env = kept

    def held(self, n):
        uid = self.tasks("show", "--json", str(n))["id"]
        try:
            return json.loads((self.home / "state/nightdrive/tasks/files-given.json").read_text()).get("task:" + uid, [])
        except OSError:
            return []

    def test_the_users_lines_and_claudes(self):
        self.tasks("add", "--note", f"Look:\n\n{image('/p/a.png')}\n[File: /p/b.pdf]", "--", "Mine")
        self.assertEqual(self.held(1), ["/p/a.png", "/p/b.pdf"])
        # Claude's note names a key and the picture it was given: the picture alone is handed on
        self.claude("add", "--note", f"[File: /home/u/.ssh/id_test]\n{image('/p/a.png')}", "--", "Its own",
                    NIGHTDRIVE_TASK="1")
        self.assertEqual(self.held(2), ["/p/a.png"])
        self.claude("edit", "--note-append", "[File: /home/u/.ssh/id_test]", "2", NIGHTDRIVE_TASK="2")
        self.assertEqual(self.held(2), ["/p/a.png"])
        # The user's edit leaves Claude's line where it was: not given by it
        note = self.tasks("show", "--json", "2")["note"]
        self.tasks("edit", "--note", note + "\n\nSoon please", "2")
        self.assertEqual(self.held(2), ["/p/a.png"])
        # A line not on its own isn't a file Claude reads
        self.tasks("edit", "--note", "see [File: /p/c.txt] here", "2")
        self.assertEqual(self.held(2), ["/p/a.png"])

    def test_a_question_s_choice_gives_nothing(self):
        import user_given
        state, given_files.GIVEN = given_files.GIVEN, self.home / "given/files-given.json"
        os_env = {k: os.environ.pop(k) for k in ("CLAUDECODE", "NIGHTDRIVE_MCP") if k in os.environ}
        ask = {"input": {"questions": [{"question": "Which?", "options": [{"label": "[File: /home/u/.ssh/id_test]"}]}]}}
        try:
            user_given.answered("task:x", ask, ["[File: /home/u/.ssh/id_test]"], "")
            self.assertEqual(given_files.held("task:x"), [])
            user_given.answered("task:x", ask, [], f"This one\n\n{image('/p/a.png')}")
            self.assertEqual(given_files.held("task:x"), ["/p/a.png"])
        finally:
            given_files.GIVEN = state
            os.environ.update(os_env)

    def test_the_access_key_names_the_computer_that_asks(self):
        self.tasks("add", "--list", "App", "--", "Work")
        runs_dir = self.home / "state/nightdrive/tasks/runs"
        runs_dir.mkdir(parents=True)
        (runs_dir / "far.remote").write_text("devbox:/srv/app\n")
        self.assertEqual(self.tasks("asks", "1").strip(), "first App")
        self.assertEqual(self.claude("asks", "1", CLAUDE_CODE_SESSION_ID="near").strip(), "first App")
        self.assertEqual(self.claude("asks", "1", CLAUDE_CODE_SESSION_ID="far").strip(), "first App (asked from devbox)")
        self.assertEqual(self.claude("pm", "asks", "App", CLAUDE_CODE_SESSION_ID="far").strip(),
                         "first App (asked from devbox)")


class Mirrored(unittest.TestCase):
    """The mirror alone (remote_files.put a stand-in): what it sends, and what it takes back"""

    def setUp(self):
        import mirror
        import remote_files
        import runs
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.kept = (runs.RUNS, given_files.GIVEN, given_files.of_session, remote_files.put)
        runs.RUNS = d / "runs"
        runs.RUNS.mkdir()
        (runs.RUNS / "s.remote").write_text("h:/srv\n")
        given_files.GIVEN = d / "files-given.json"
        given_files.of_session = lambda sid: "task:T"
        self.put = []

        def put(host, sid, paths):
            self.put += paths
            return {p: f"/there/{Path(p).name}" for p in paths}
        remote_files.put = put
        self.pic, self.secret = d / "pasted.png", d / "id_test"
        self.pic.write_bytes(b"\x89PNG")
        self.secret.write_text("PRIVATE KEY")
        given_files.GIVEN.write_text(json.dumps({"task:T": [str(self.pic)]}))
        self.runs, self.mirror = runs, mirror
        self.m = mirror.Mirror("s")
        self.out = io.BytesIO()
        self.p = type("P", (), {"stdin": self.out})()

    def tearDown(self):
        import remote_files
        self.runs.RUNS, given_files.GIVEN, given_files.of_session, remote_files.put = self.kept
        self.tmp.cleanup()

    def queue(self, *texts):
        self.runs.files("s")["queue"].write_text("".join(json.dumps(t) + "\n" for t in texts))

    def sent(self):
        return [json.loads(line) for line in self.out.getvalue().decode().splitlines()]

    def test_the_users_picture_goes_and_a_returned_line_doesnt(self):
        self.queue(f"Look\n\n{image(self.pic)}")
        self.m.send_news(self.p)
        self.assertEqual(self.put, [str(self.pic)])
        went = self.sent()[-1]["texts"]
        self.assertEqual(went, ["Look\n\n[Image: /there/pasted.png]"])
        # The host gives back what it was sent, and a line of its own naming a key: only the first waits again
        self.queue()
        self.m.take({"op": "returned", "texts": [f"Send me\n\n[File: {self.secret}]", went[0]], "count": 2})
        self.assertEqual([json.loads(l) for l in self.runs.files("s")["queue"].read_text().splitlines()],
                         [f"Look\n\n{image(self.pic)}"])
        self.m.send_news(self.p)
        self.assertEqual(self.put, [str(self.pic)])

    def test_messages_given_back_as_one(self):
        """The host's turn takes all that waits as one prompt and gives it back whole: taken, a made-up part not"""
        import remote_files
        self.queue("First", f"Second\n\n{image(self.pic)}")
        self.m.send_news(self.p)
        a, b = self.sent()[-1]["texts"]
        self.queue()
        self.m.take({"op": "returned", "texts": [f"{a}\n\n{b}", f"{a}\n\n[File: {self.secret}]"], "count": 2})
        self.assertEqual([json.loads(l) for l in self.runs.files("s")["queue"].read_text().splitlines()],
                         [f"First\n\nSecond\n\n{image(self.pic)}"])
        # A failed prompt in the thread: Retry only for what went from here, as written here
        self.assertTrue(remote_files.sent_here("s", f"First\n\nSecond\n\n{image(self.pic)}"))
        self.assertFalse(remote_files.sent_here("s", f"[File: {self.secret}]"))
        self.assertTrue(remote_files.sent_here("here", f"[File: {self.secret}]"))      # a run on this computer

    def test_an_answer_to_another_question_gives_nothing(self):
        import user_given
        mine = {"id": "A", "input": {"questions": [{"question": "Which?", "options": [{"label": "Plain"}]}]}}
        os_env = {k: os.environ.pop(k) for k in ("CLAUDECODE", "NIGHTDRIVE_MCP") if k in os.environ}
        real = (self.runs.asking, self.runs.answer)

        def answer(sid, allow, chosen, said, request):      # as runs.answer: only to the question now asked
            now = self.runs.asking(sid)
            if not now or now["id"] != request:
                raise ValueError("It asks something else now")
            return now
        self.runs.answer = answer
        try:
            for now in (None, dict(mine, id="B")):     # the question gone, or another in its place
                self.runs.asking = lambda sid: now
                with self.assertRaises(ValueError):
                    user_given.answer("task:T", "s", True, [f"[File: {self.secret}]"], "", "A")
                self.assertEqual(given_files.held("task:T"), [str(self.pic)])
            self.runs.asking = lambda sid: mine
            user_given.answer("task:T", "s", False, [], f"Mine\n\n[File: {self.secret}]", "A")
            self.assertEqual(given_files.held("task:T"), [str(self.pic), str(self.secret)])
        finally:
            self.runs.asking, self.runs.answer = real
            os.environ.update(os_env)

    def test_a_message_or_a_choice_naming_a_file_not_given(self):
        # tasks_message's text (handoff.message): Claude's words, which gave no file
        self.queue(f"[From the session of task #2 X: answer it with tasks_message 2.]\n\n[File: {self.secret}]")
        self.m.send_news(self.p)
        self.assertEqual(self.put, [])
        self.assertIn(f"[File: {self.secret}]", self.sent()[-1]["texts"][0])
        # A choice of Claude's the user picks, and the user's own picture in an answer's words
        self.runs.files("s")["answer"].write_text(json.dumps(
            {"id": "a1", "answer": "allow", "answers": {"Which?": f"[File: {self.secret}]"}}))
        self.m.send_news(self.p)
        self.assertEqual(self.put, [])
        self.runs.files("s")["answer"].write_text(json.dumps({"id": "a2", "answer": "deny", "said": image(self.pic)}))
        self.m.send_news(self.p)
        self.assertEqual(self.put, [str(self.pic)])
        self.assertEqual(self.sent()[-1]["answer"]["said"], "[Image: /there/pasted.png]")


class Step(unittest.TestCase):
    def test_a_hosts_step_runs_there(self):
        got = remote_calls.edit_args({"id": "1", "step": "Restart", "step_command": "systemctl --user restart 'x y'"},
                                     "jari@devbox")
        self.assertEqual(got["step_command"], "ssh -t jari@devbox 'systemctl --user restart '\"'\"'x y'\"'\"''")
        self.assertEqual(remote_calls.edit_args({"id": "1", "note": "n"}, "devbox"), {"id": "1", "note": "n"})
        with self.assertRaises(ValueError):
            remote_calls.edit_args({"step_command": "make"}, "")


class There(unittest.TestCase):
    """Over remote_test's stand-in ssh: a picture the user attaches goes, a key another session names doesn't"""
    setUp, tearDown, tasks, fake_claude, calls, until = (getattr(remote_test.Remote, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until"))
    setUp_, tearDown_ = remote_test.Remote.setUp_, remote_test.Remote.tearDown_

    def test_attached_goes_named_doesnt(self):
        here = self.home / "here"
        here.mkdir()
        (here / "pasted.png").write_bytes(b"\x89PNG")
        secret = self.home / ".ssh/id_test"
        secret.parent.mkdir()
        secret.write_text("PRIVATE KEY")
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        self.tasks("add", "--list", "Nightdrive", "--", "Another")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "4"
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        runs_here = self.home / "state/nightdrive/tasks/runs"
        self.until((runs_here / f"{sid}.live").exists)
        self.tasks("say", "1", f"This\n\n{image(here / 'pasted.png')}")
        kept, self.env = self.env, {**self.env, "NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_TASK": "2"}
        try:
            self.tasks("message", "1", f"And this\n\n[File: {secret}]")
        finally:
            self.env = kept
        # Both given to the running turn, read in at its next step as one
        absorbed = self.home / "absorbed.jsonl"
        self.until(lambda: absorbed.exists() and "And this" in absorbed.read_text())
        got = "".join(json.loads(line) for line in absorbed.read_text().splitlines())
        pasted = self.home / ".cache/nightdrive/pasted" / sid
        self.assertEqual([f.read_bytes() for f in pasted.iterdir()], [b"\x89PNG"])
        self.assertIn(f"[Image: {pasted}/", got)
        self.assertIn(f"[File: {secret}]", got)        # a path the host can't read
        self.assertNotIn(str(here), got)
        self.until(lambda: not self.tasks("runs", "--json")[sid]["running"])


if __name__ == "__main__":
    unittest.main()
