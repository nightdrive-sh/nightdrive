#!/usr/bin/env python3
"""A run on another computer when things go wrong (#4706): `.github/ci/check.py --test
plugins/tasks/lib/remote_faults_test.py`.
- The link breaks after the host began the turn (launch's answer lost): the run shows, a message reaches it, Stop ends it.
- A host out of reach: Stop ends the run here, and its mirror; a mirror that shows nothing gives up in time.
- A call the host wrote that isn't as expected, one whose making raises, an answer that can't be kept: each answered,
  and the next call made.
- One long line (a call's files) over a slow link isn't taken for a dead one.
- A project manager begun on another computer stays there; connect gives up on a host that never answers; a turn the
  host couldn't start gives its message back once, not for good (#4703).

"ssh" is remote_test's stand-in (the command run here, in the test's home), with faults switched on by files in the
home: ssh-drop (launch's answer lost, once), ssh-down (the host out of reach)."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# The modules below find their folders at import: this test's own, never the user's
STATE = tempfile.TemporaryDirectory()
os.environ.update(XDG_STATE_HOME=STATE.name, NIGHTDRIVE_TASKS_DIR=os.path.join(STATE.name, "tasks"))

import mirror  # noqa: E402
import pm  # noqa: E402
import remote  # noqa: E402
import remote_agent  # noqa: E402
import remote_calls  # noqa: E402
import remote_test  # noqa: E402
import runs  # noqa: E402

FAULTY_SSH = f"""#!{sys.executable}
import os, subprocess, sys
a = sys.argv[1:]
while a and a[0] == "-o":
    a = a[2:]
a = a[1:] if a[:1] == ["--"] else a
home = os.environ["HOME"]
if os.path.exists(os.path.join(home, "ssh-down")):
    sys.stderr.write("ssh: connect to host {{}} port 22: Connection timed out\\n".format(a[0]))
    sys.exit(255)
drop = os.path.join(home, "ssh-drop")
p = subprocess.Popen(["sh", "-c", a[1]], stdout=subprocess.PIPE)
for line in p.stdout:
    if line.startswith(b'{{"started"') and os.path.exists(drop):
        os.unlink(drop)                 # the host began it; its answer never comes
        sys.stderr.write("client_loop: send disconnect: Broken pipe\\n")
        os._exit(255)
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()
sys.exit(p.wait())
"""


class Faults(unittest.TestCase):
    # remote_test.Remote's home and helpers, not its tests
    setUp_, tearDown_, tasks, fake_claude, calls, until, runs, remote_setUp, tearDown = (
        getattr(remote_test.Remote, n) for n in ("setUp_", "tearDown_", "tasks", "fake_claude", "calls", "until",
                                                 "runs", "setUp", "tearDown"))

    def setUp(self):
        self.remote_setUp()
        (self.home / "ssh").write_text(FAULTY_SSH)
        self.runs_here = self.home / "state/nightdrive/tasks/runs"
        self.there_runs = self.home / "state/nightdrive/remote-runs"

    def start_there(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "30", "30"
        return log

    def test_link_breaks_as_the_turn_starts(self):
        log = self.start_there()
        (self.home / "ssh-drop").touch()
        sid = self.tasks("start", "--json", "1")["session"]
        self.assertFalse((self.home / "ssh-drop").exists())       # the answer was lost
        self.calls(log, 1)
        # The mirror found the turn: it shows, its messages reach it, Stop stops it there
        self.assertTrue(self.until(lambda: self.runs().get(sid, {}).get("running")))
        self.until((self.runs_here / f"{sid}.live").exists)
        self.assertTrue(self.tasks("say", "--json", "1", "and more")["sent"])
        self.until((self.runs_here / f"{sid}.sent").exists)
        self.tasks("stop", "1")
        self.until(lambda: not self.runs()[sid]["running"])
        self.assertFalse(remote_agent.pid_check.pid(self.there_runs / f"{sid}.pid", sid, ("turn.py",)))

    def test_an_actions_task_stays_when_its_start_is_unclear(self):
        """Claude may be at work there: the task isn't trashed, and the action run again is that task's (#5024)"""
        log = self.start_there()
        self.tasks("action", "Nightdrive", "--add", "Deploy", "--ask", "Deploy to production")
        # The answer is lost and the host stays out of reach
        ssh = self.home / "ssh"
        ssh.write_text(FAULTY_SSH.replace("os.unlink(drop)", "os.rename(drop, os.path.join(home, 'ssh-down'))"))
        self.env["FAKE_SLEEP"] = self.env["FAKE_STEP"] = "60"
        for argv, title in ((("--run", "Deploy"), "Deploy"), (("--new",), "New action")):
            (self.home / "ssh-drop").touch()
            self.assertIn("isn't known yet", self.tasks("action", "Nightdrive", *argv, ok=False).stderr)
            (self.home / "ssh-down").unlink()
            task, = [t for t in self.tasks("list", "--json")["tasks"] if t["title"] == title]
            # The host is back: the turn shows
            self.until(lambda: self.runs().get(task["session"], {}).get("running"), wait=40)
            if title == "Deploy":       # a second press isn't a second run
                row = self.tasks("action", "--json", "Nightdrive")["actions"][0]
                self.assertEqual((row["number"], bool(row["running"])), (task["number"], True))
                self.assertIn("already running", self.tasks("action", "Nightdrive", "--run", "Deploy", ok=False).stderr)
            self.tasks("stop", str(task["number"]))
        self.assertEqual(len(self.calls(log, 2)), 2)

    def test_stop_with_the_host_out_of_reach(self):
        self.start_there()
        sid = self.tasks("start", "--json", "1")["session"]
        self.until(lambda: self.runs().get(sid, {}).get("running"))
        turn_there = int((self.there_runs / f"{sid}.pid").read_text())
        (self.home / "ssh-down").touch()
        self.tasks("stop", "1")
        self.assertFalse(self.runs()[sid]["running"])
        self.assertIn("Stopped here only", (self.runs_here / f"{sid}.jsonl").read_text())
        # Its mirror ends too, and isn't started again
        self.until(lambda: not remote.mirror_alive(sid))
        self.assertFalse(self.runs()[sid]["running"])
        os.kill(turn_there, 15)

    def test_a_stopped_mark_is_cleared_by_the_next_launch(self):
        self.start_there()
        sid = self.tasks("start", "--json", "1")["session"]
        self.until(lambda: self.runs().get(sid, {}).get("running"))
        (self.home / "ssh-down").touch()
        self.tasks("stop", "1")
        (self.home / "ssh-down").unlink()
        self.tasks("stop", "1", ok=False)       # nothing runs here: the host's turn goes on, unseen
        # Its next launch finds it there ("runs already"), and shows it again
        self.assertIn("runs on the host already", self.tasks("start", "1", ok=False).stderr)
        self.assertFalse((self.runs_here / f"{sid}.stopped").exists())
        self.until(lambda: self.runs()[sid]["running"])
        self.tasks("stop", "1")
        self.until(lambda: not self.runs()[sid]["running"])


class Calls(unittest.TestCase):
    def setUp(self):
        self.sid = f"call{time.time_ns()}-0000-0000-0000-000000000000"
        runs.RUNS.mkdir(parents=True, exist_ok=True)
        remote.files(self.sid)["remote"].write_text("host:/srv\n")
        self.m = mirror.Mirror(self.sid)

    def answers(self, n):
        out = []
        for _ in range(n):
            out.append(self.m.outbox.get(timeout=10))
        return dict(out)

    def test_killed_between_append_and_save(self):
        # The host sends a tail again from the place last saved: one appended but not saved came twice (#4709)
        tail = lambda at, data: {"op": "tail", "file": "events", "at": at, "to": at + len(data), "data": data}
        self.m.take(tail(0, "A\n"))
        real, calls = self.m.save, []

        def killed():
            calls.append(1)
            if len(calls) == 2:
                raise KeyboardInterrupt     # after the append, before its place is kept
            real()
        self.m.save = killed
        with self.assertRaises(KeyboardInterrupt):
            self.m.take(tail(2, "B\n"))
        again = mirror.Mirror(self.sid)
        again.take(tail(2, "B\n"))
        self.assertEqual(runs.files(self.sid)["events"].read_text(), "A\nB\n")
        self.assertEqual(again.at["events"], 4)

    def test_killed_before_the_append_keeps_a_line_written_since(self):
        # Pending kept, nothing appended, then a Stop wrote its end here (remote.end_here): that line stays, and the
        # tail comes again from where it was (#4709)
        tail = lambda at, data: {"op": "tail", "file": "events", "at": at, "to": at + len(data), "data": data}
        self.m.take(tail(0, "A\n"))
        ev = runs.files(self.sid)["events"]
        self.m.pending = {"file": "events", "size": 2, "len": 2, "sha": "0" * 64, "to": 4, "id": ""}
        self.m.save()
        with open(ev, "a") as f:
            f.write('{"type": "nightdrive_end"}\n')
        again = mirror.Mirror(self.sid)
        self.assertEqual(again.at["events"], 2)
        self.assertEqual(ev.read_text(), 'A\n{"type": "nightdrive_end"}\n')

    def test_bad_calls_answered_and_the_next_made(self):
        made = []

        def apply(sid, call, host=""):
            if call["id"] == "boom":
                raise RuntimeError("made to fail")
            made.append(call["id"])
            return {"content": [{"type": "text", "text": "ok"}]}
        with mock.patch.object(remote_calls, "_apply", apply):
            self.m.take_calls({"op": "calls", "at": 0, "to": 50, "calls": [
                "not a call", {"name": "no id"},
                {"id": "boom", "name": "tasks_get", "arguments": {}},
                {"id": "good", "name": "tasks_done", "arguments": {}}]})
            got = self.answers(2)
        self.assertTrue(got["boom"]["isError"])
        self.assertEqual((made, got["good"].get("isError")), (["good"], None))
        self.assertEqual(self.m.at["calls"], 50)

    def test_answer_that_cant_be_kept_still_goes(self):
        def write(path, text):
            raise OSError(28, "No space left on device")
        with mock.patch.object(remote_calls, "_apply", lambda *a: {"content": []}), \
                mock.patch.object(mirror.store, "write", write):
            self.m.take_calls({"op": "calls", "at": 0, "to": 10, "calls": [{"id": "a", "name": "tasks_get"},
                                                                            {"id": "b", "name": "tasks_get"}]})
            self.assertEqual(set(self.answers(2)), {"a", "b"})

    def test_apply_never_raises(self):
        # The review's EVIL=badcall: its thread ended, and no later call of the run was made
        got = remote_calls.apply(self.sid, {"id": "bad", "name": "inbox_post", "arguments": {"title": "x", "actions": 5}})
        self.assertIn("actions", got["content"][0]["text"])
        for call in (5, {"name": "inbox_post", "arguments": 5}, {"name": "inbox_post", "arguments": {}, "files": 5}):
            self.assertTrue(remote_calls.apply(self.sid, call)["isError"])
        with mock.patch.object(remote_calls.tempfile, "mkdtemp", side_effect=OSError(28, "No space left")):
            self.assertTrue(remote_calls.apply(self.sid, {"name": "tasks_get", "arguments": {}})["isError"])

    def test_slow_long_line(self):
        # A call carrying ~3 MB, its line coming over 3 s with SILENT 1 s: taken whole, and made
        big = "A" * 3_000_000
        line = json.dumps({"op": "calls", "at": 0, "to": 9, "calls": [
            {"id": "slow", "name": "tasks_get", "arguments": {}, "files": [{"name": "f", "data": big}]}]}) + "\n"
        script = ("import sys, time\nline = sys.stdin.read()\nfor i in range(0, len(line), len(line) // 10):\n"
                  "    sys.stdout.write(line[i:i + len(line) // 10]); sys.stdout.flush(); time.sleep(0.3)\n")
        made = []
        p = subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p.stdin.write(line.encode())
        p.stdin.close()
        p.stdin = open(os.devnull, "wb")        # what the mirror sends goes nowhere
        with mock.patch.object(mirror, "SILENT", 1.0), mock.patch.object(remote, "connect", lambda *a: p), \
                mock.patch.object(remote_calls, "_apply", lambda sid, c, h: made.append(c["id"]) or {"content": []}):
            self.m.session()
            for _ in range(100):
                if made:
                    break
                time.sleep(0.1)
        self.assertEqual(made, ["slow"])

    def test_gives_up_only_when_nothing_shows_it(self):
        self.m.last_heard = self.m.launched = time.time() - 2 * mirror.GIVE_UP
        self.assertTrue(self.m.given_up())
        runs.files(self.sid)["pid"].write_text("1\n")
        self.assertFalse(self.m.given_up())
        runs.files(self.sid)["pid"].unlink()


class Unclear(unittest.TestCase):
    """A launch whose answer was lost: its prompt back in the queue unless the host ran it (the review's findings)"""
    def setUp(self):
        self.sid = f"uncl{time.time_ns()}-0000-0000-0000-000000000000"
        runs.RUNS.mkdir(parents=True, exist_ok=True)
        remote.files(self.sid)["remote"].write_text("host:/srv\n")
        self.m = mirror.Mirror(self.sid)

    def settle(self, **st):
        remote.files(self.sid)["unclear"].write_text(json.dumps({"launch": "L1", "text": "Do it"}))
        self.m.settle_unclear(st)
        self.assertFalse(remote.files(self.sid)["unclear"].exists())
        got = runs.message_queue.texts(runs.files(self.sid)["queue"])
        runs.files(self.sid)["queue"].unlink(missing_ok=True)
        return got

    def test_requeued_unless_it_ran_there(self):
        self.assertEqual(self.settle(launch="L0", running=False, hold=None), ["Do it"])     # never got there
        self.assertEqual(self.settle(launch="L1", running=True, hold=None), [])            # runs
        self.assertEqual(self.settle(launch="L1", running=False, hold=None), [])           # ran and ended
        self.assertEqual(self.settle(launch="L1", running=False, hold=[]), ["Do it"])      # Claude held: not taken

    def test_failed_launch_keeps_the_marker_it_had(self):
        f = remote.files(self.sid)["remote"]
        f.write_text("hostA:/p\n")
        spec = {"sid": self.sid, "dir": "hostB:/q", "prompt": "x", "env": {}}
        with mock.patch.object(remote, "call", side_effect=ValueError("No such folder on this host: /q")), \
                mock.patch.object(remote, "ensure_mirror"), mock.patch.object(remote_calls, "tools", return_value=[]):
            with self.assertRaises(ValueError):
                remote.launch(self.sid, spec)
        self.assertEqual(f.read_text(), "hostA:/p\n")


class Small(unittest.TestCase):
    def test_pm_stays_on_its_host(self):
        lst = {"name": "Nightdrive", "id": "x"}
        with mock.patch.object(pm.runs, "settings", return_value={"dir": "box:/srv/app"}), \
                mock.patch.object(pm.work, "folder", return_value="/elsewhere"):
            self.assertEqual(pm.place(lst, "sid"), "box:/srv/app")

    def test_connect_gives_up_on_a_silent_host(self):
        with tempfile.TemporaryDirectory() as d:
            ssh = Path(d) / "ssh"
            ssh.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(60)\n")
            ssh.chmod(0o755)
            began = time.time()
            with mock.patch.object(remote, "SSH", [str(ssh)]), mock.patch.object(remote, "FIRST_TIMEOUT", 1):
                with self.assertRaises(ValueError):
                    remote.connect("box", ["check", "/"])
            self.assertLess(time.time() - began, 10)

    def test_a_turn_the_host_couldnt_start(self):
        # kick took the message: it goes back to Tasks once, the run ends in error, and the same message coming
        # back from Tasks doesn't start it again (#4703)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(remote_agent, "RUNS", Path(d)), \
                mock.patch.dict(os.environ), \
                mock.patch.object(remote_agent, "start", return_value={"error": "systemd-run on the host: no"}):
            sid = "kick0000-0000-0000-0000-000000000000"
            remote_agent.write_json(remote_agent.path(sid, ".json"), {"sid": sid, "prompt": ""})
            self.assertTrue(remote_agent.sync_queue(sid, ["hello"], 0))
            self.assertEqual(remote_agent.taken(sid, ".returned"), ["hello"])
            self.assertIn("systemd-run", remote_agent.path(sid, ".jsonl").read_text())
            with mock.patch.object(remote_agent, "kick") as kick:
                self.assertTrue(remote_agent.sync_queue(sid, ["hello"], 1))
                kick.assert_not_called()
                self.assertTrue(remote_agent.sync_queue(sid, ["hello", "new one"], 1))
                kick.assert_called_once()


if __name__ == "__main__":
    unittest.main()
