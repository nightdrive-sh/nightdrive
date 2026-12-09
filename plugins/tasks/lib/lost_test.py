#!/usr/bin/env python3
"""No message is lost on its way to Claude (#4703): run with `.github/ci/check.py --test plugins/tasks/lib/lost_test.py`.
Each way one was: two at the same moment to a project manager (or an app's conversation) with no turn running, one
given to Claude and unread when its turn was stopped, ended or turn.py was killed, a turn that couldn't start, and a
line of the queue that can't be read. Each then comes to a turn exactly once or still waits in the queue, and its
sender is told the truth. Claude Code is work_test.py's fake, systemd one that gives a unit's name to one process at a
time, as the real one does."""

import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import message_queue  # noqa: E402
import sent  # noqa: E402
import turn  # noqa: E402
import work_test  # noqa: E402

SYSTEMD_RUN = """#!{python}
import fcntl, os, subprocess, sys
unit = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--unit="))
env, i = dict(os.environ), 1
while sys.argv[i].startswith("--"):
    if sys.argv[i].startswith("--setenv="):
        k, v = sys.argv[i][9:].split("=", 1)
        env[k] = v
    i += 1
f = open({rt!r} + "/" + unit + ".unit", "a")
try:
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(f"Failed to start transient service unit: Unit {{unit}}.service was already loaded or has a fragment file.")
subprocess.Popen(sys.argv[i:], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 start_new_session=True, pass_fds=[f.fileno()])
"""


class Base(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def file(self, sid, suffix):
        return Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}{suffix}"

    def waits(self, sid):
        return message_queue.texts(self.file(sid, ".queue"))

    def systemd(self):
        rt, bin_ = self.home / "rt", self.home / "bin"
        (rt / "systemd").mkdir(parents=True)
        (rt / "systemd/private").write_text("")
        bin_.mkdir()
        (bin_ / "systemd-run").write_text(SYSTEMD_RUN.format(python=sys.executable, rt=str(rt)))
        (bin_ / "systemd-run").chmod(0o755)
        self.env.update(XDG_RUNTIME_DIR=str(rt), PATH=f"{bin_}:{self.env['PATH']}")

    def unit(self, sid):
        """The unit's name taken, as by a turn.py that is still ending, until the file is closed"""
        f = open(self.home / "rt" / f"nightdrive-task-{sid[:8]}.unit", "a")
        fcntl.flock(f, fcntl.LOCK_EX)
        self.addCleanup(f.close)
        return f

    def got(self, log, word):
        """How many times Claude got it: as a turn's prompt, or read in during one"""
        read = log.with_name("absorbed.jsonl")
        said = [json.loads(l)["argv"][-1] for l in log.read_text().splitlines()]
        said += [json.loads(l) for l in read.read_text().splitlines()] if read.exists() else []
        return sum(t.count(word) for t in said)


class AtOnce(Base):
    def at_once(self, argv, log, sid):
        """Two messages at the same moment: one turn, and the other in it"""
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "3", "0.3"
        ps = [subprocess.Popen([sys.executable, str(HERE / "cli.py"), *argv, f"REPORT-{i}"], env=self.env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(2)]
        outs = [p.communicate(timeout=30) for p in ps]
        self.assertEqual([p.returncode for p in ps], [0, 0], outs)
        self.until(lambda: all(self.got(log, f"REPORT-{i}") for i in range(2)))
        self.ended(sid, 2)
        self.assertEqual([self.got(log, f"REPORT-{i}") for i in range(2)], [1, 1])
        self.assertEqual(self.waits(sid), [])
        self.assertEqual(len(self.calls(log, 2)), 2, "the first turn and one more: one Claude at a time")
        return [json.loads(o) for o, _ in outs]

    def test_to_a_project_manager(self):
        for systemd in (True, False):
            with self.subTest(systemd=systemd):
                self.tearDown()
                self.setUp()
                self.project()
                log = self.fakes()
                if systemd:
                    self.systemd()
                sid = self.tasks("pm", "--json", "start", "Nightdrive", "hello")["session"]
                self.ended(sid, 1)
                outs = self.at_once(("pm", "--json", "message", "Nightdrive"), log, sid)
                how = sorted(o["delivered"] for o in outs)
                self.assertEqual(how[1], "turn")
                self.assertIn(how[0], ("sent", "queued"))

    def test_to_an_apps_conversation(self):
        log = self.fakes()
        argv = ("chat", "--json", "--dir", str(self.home), "--name", "Story", "say", "story:1")
        sid = self.tasks(*argv, "hello")["session"]
        self.ended(sid, 1)
        outs = self.at_once(argv, log, sid)
        self.assertEqual(sorted(o["queued"] or o["sent"] for o in outs), [False, True])

    def test_the_first_lines_make_one_session(self):
        self.fakes()
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "2", "0.3"
        argv = [sys.executable, str(HERE / "cli.py"), "chat", "--json", "--dir", str(self.home), "--name", "Story", "say"]
        ps = [subprocess.Popen([*argv, key, "Hi"], env=self.env, text=True, stdout=subprocess.PIPE)
              for key in ("story:1", "story:1", "story:2", "story:3")]
        sids = [json.loads(p.communicate(timeout=30)[0])["session"] for p in ps]
        self.assertEqual(sids[0], sids[1])
        # and each conversation's is kept, though all are in one file
        self.assertEqual([self.tasks("chat", "--json", "show", f"story:{i}")["session"] for i in (1, 2, 3)], sids[1:])


class Unread(Base):
    """turn.py by itself, with a Claude that gives its result before it has read the message given mid-turn"""

    def turn(self, after):
        d = Path(self.home)
        claude = d / "late"
        claude.write_text(f"""#!{sys.executable}
import json, sys, time
first = sys.stdin.readline()
open({str(d / "first")!r}, "a").write(first)
print(json.dumps({{"type": "system", "subtype": "init"}}), flush=True)
if "PROMPT" in first:
    sys.stdin.readline()
    print(json.dumps({{"type": "result", "result": "ok"}}), flush=True)
    time.sleep({after})
else:
    print(json.dumps({{"type": "result", "result": "ok"}}), flush=True)
""")
        claude.chmod(0o755)
        (d / "s1.json").write_text(json.dumps({"sid": "s1", "number": 0, "name": "x", "dir": str(d), "mode": "do",
                                               "prompt": "PROMPT", "claude": str(claude), "env": {}}))
        p = subprocess.Popen([sys.executable, str(HERE / "turn.py"), "s1"], env={**self.env, "NIGHTDRIVE_RUNS": str(d)})
        self.until((d / "s1.live").exists)
        message_queue.add(d / "s1.queue", "LATE")
        self.until(lambda: '"nightdrive_end"' in (d / "s1.jsonl").read_text())
        return d, p

    def firsts(self, d):
        return [json.loads(l)["message"]["content"] for l in (d / "first").read_text().splitlines()]

    def test_a_stop_before_its_turn(self):
        d, p = self.turn(20)
        self.assertEqual(sent.texts(d / "s1.sent"), ["LATE"], "shown until its turn begins")
        p.terminate()
        p.wait(20)
        self.assertEqual(message_queue.texts(d / "s1.queue"), ["LATE"])
        self.assertFalse((d / "s1.sent").exists())

    def test_claude_ends_before_its_turn(self):
        d, p = self.turn(0.5)
        p.wait(20)
        self.assertEqual(self.firsts(d), ["PROMPT", "LATE"])        # a new process's turn
        self.assertEqual([x for x in (d / "s1.queue", d / "s1.sent") if x.exists()], [])

    def test_turn_py_killed_before_its_turn(self):
        d, p = self.turn(20)
        p.kill()
        p.wait(20)
        self.assertEqual(sent.texts(d / "s1.sent"), ["LATE"])


class Killed(Base):
    def test_what_it_had_sent_comes_first_at_continue(self):
        self.project()
        log = self.fakes()
        self.env["FAKE_SLEEP"] = "30"
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.until(self.file(sid, ".live").exists)
        self.tasks("say", "1", "MIDTURN")
        self.until(self.file(sid, ".sent").exists)
        os.kill(int(self.file(sid, ".pid").read_text()), signal.SIGKILL)
        work_test.settle(self.home, 0)
        message_queue.add(self.file(sid, ".queue"), "AFTER")
        os.utime(self.file(sid, ".json"), (time.time() - 60,) * 2)      # not a turn still starting (one_run.alive)
        self.env["FAKE_SLEEP"] = "0"
        self.tasks("start", "--json", "1")
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "MIDTURN\n\nAFTER")
        self.ended(sid, 1)
        self.assertEqual((self.got(log, "MIDTURN"), self.waits(sid), self.file(sid, ".sent").exists()), (1, [], False))

    def test_a_project_managers_too(self):
        # What the killed one had sent comes back with the next turn, read or not given twice
        self.project()
        log = self.fakes()
        sid = self.tasks("pm", "--json", "start", "Nightdrive", "hello")["session"]
        self.ended(sid, 1)
        message_queue.write(self.file(sid, ".sent"), [{"read": "READ"}, "UNREAD"])
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "2", "0.3"
        self.tasks("pm", "say", "Nightdrive", "NEXT")
        self.ended(sid, 2)
        self.assertEqual([self.got(log, w) for w in ("NEXT", "UNREAD", "READ")], [1, 1, 1])    # UNREAD holds READ
        self.assertEqual((self.waits(sid), self.file(sid, ".sent").exists()), ([], False))

    def test_what_waited_after_a_stop_goes_first(self):
        # A project manager's and an app's conversation as a task's run: what waited goes with the new message,
        # before it, as the README says (#4709); it came after
        self.project()
        log = self.fakes()
        sid = self.tasks("pm", "--json", "start", "Nightdrive", "hello")["session"]
        self.ended(sid, 1)
        message_queue.add(self.file(sid, ".queue"), "WAITED")
        self.tasks("pm", "say", "Nightdrive", "NEXT")
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "WAITED\n\nNEXT")
        self.ended(sid, 2)
        self.assertEqual(self.waits(sid), [])
        argv = ("chat", "--json", "--dir", str(self.home), "--name", "Story", "say", "story:1")
        sid = self.tasks(*argv, "hi")["session"]
        self.ended(sid, 1)
        message_queue.add(self.file(sid, ".queue"), "WAITED")
        self.tasks(*argv, "NEXT")
        self.assertEqual(self.calls(log, 4)[3]["argv"][-1], "WAITED\n\nNEXT")


class CantStart(Base):
    def begun(self):
        self.project()
        log = self.fakes()
        self.systemd()
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        return sid, log

    def test_what_waited_waits_on_and_retry_works(self):
        sid, log = self.begun()
        for t in ("ONE", "TWO"):
            message_queue.add(self.file(sid, ".queue"), t)
        spec = self.file(sid, ".json").read_text()
        taken = self.unit(sid)
        p = self.tasks("say", "1", "NEW", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Claude couldn't start: its last turn is still ending", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(self.waits(sid), ["ONE", "TWO"])               # each still its own, to edit or take back
        self.assertEqual(self.file(sid, ".json").read_text(), spec)
        taken.close()
        out = self.tasks("say", "--json", "1", "NEW")                   # Retry, at once
        self.assertEqual((out["queued"], out["sent"], out.get("already")), (False, False, None))
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "ONE\n\nTWO\n\nNEW")
        self.ended(sid, 2)
        self.assertEqual(self.waits(sid), [])

    def test_systemds_own_words(self):
        sid, _ = self.begun()
        (self.home / "bin/systemd-run").write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n")
        message_queue.add(self.file(sid, ".queue"), "WAITS")
        p = self.tasks("start", "1", ok=False)
        self.assertIn("Claude couldn't start: Failed to connect to bus", p.stderr)
        self.assertEqual(self.waits(sid), ["WAITS"])

    def test_a_project_manager(self):
        self.project()
        log = self.fakes()
        self.systemd()
        sid = self.tasks("pm", "--json", "start", "Nightdrive", "hello")["session"]
        self.ended(sid, 1)
        taken = self.unit(sid)
        p = self.tasks("pm", "message", "Nightdrive", "REPORT", ok=False)
        self.assertIn("Claude couldn't start", p.stderr)                # the sender knows to send it again
        taken.close()
        self.assertEqual(self.tasks("pm", "--json", "message", "Nightdrive", "REPORT")["delivered"], "turn")
        self.ended(sid, 2)
        self.assertEqual(self.got(log, "REPORT"), 1)

    def test_a_unit_still_ending_is_waited_for(self):
        sid, log = self.begun()
        threading.Timer(1, self.unit(sid).close).start()
        self.assertFalse(self.tasks("say", "--json", "1", "SOON")["queued"])
        self.ended(sid, 2)
        self.assertEqual(self.got(log, "SOON"), 1)


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "s.queue"

    def test_a_line_that_cant_be_read_is_passed_by(self):
        self.path.write_bytes('"first"\n{"no": "string"}\n"half ä'.encode()[:-1])
        message_queue.add(self.path, "next")                # not glued to the half line
        self.assertEqual(turn.take_queue(self.path), "first\n\nnext")
        self.assertFalse(self.path.exists())

    def test_a_line_separator_in_a_message(self):
        said = "from a web page its next line\x85"
        message_queue.add(self.path, said)
        message_queue.add(self.path, "after")
        self.assertEqual(message_queue.take(self.path), [said, "after"])

    def test_a_change_that_fails_leaves_the_queue(self):
        message_queue.add(self.path, "kept")
        with self.assertRaises(TypeError):
            message_queue.change(self.path, lambda was: was + [object()])
        self.assertEqual(message_queue.texts(self.path), ["kept"])

    def test_many_at_once(self):
        # Writers, returns and a taker in processes of their own: each message is taken once
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import message_queue as q\n"
                "for i in range(60): (q.add if i % 2 else lambda p, t: q.requeue(p, [t]))(sys.argv[2], f'{sys.argv[3]}-{i}')")
        ps = [subprocess.Popen([sys.executable, "-I", "-c", code, str(HERE), str(self.path), str(n)]) for n in range(4)]
        got = []
        while any(p.poll() is None for p in ps):
            got += message_queue.take(self.path)
        got += message_queue.take(self.path)
        self.assertEqual([p.returncode for p in ps], [0] * 4)
        self.assertEqual(sorted(got), sorted(f"{n}-{i}" for n in range(4) for i in range(60)))


if __name__ == "__main__":
    unittest.main()
