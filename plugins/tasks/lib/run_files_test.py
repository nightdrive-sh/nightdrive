#!/usr/bin/env python3
"""A run's files kept private and small (#4707): `.github/ci/check.py --test plugins/tasks/lib/run_files_test.py`.
The MCP servers' config (their tokens) is a 0600 file whose path Claude gets, never the JSON on a command line ps
shows; the runs folder is 0700 and what a turn writes there 0600, a folder made before narrowed; SID.jsonl is cut to
its last turn once past its size and the session still goes on (resumed); the prune removes an orphan's files and
keeps a task's that is still there. Claude Code is work_test.py's fake."""

import json
import os
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import lost_test  # noqa: E402

TOKEN = "Bearer not-a-real-token-4707"    # gitleaks:allow (a made-up key in a test)


def mode(p):
    return stat.S_IMODE(p.stat().st_mode)


class RunFiles(lost_test.Base):
    def runs(self):
        return Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"

    def with_server(self):
        """A project with an MCP server whose config carries a token, picked for its sessions"""
        folder = self.project()
        conf = self.home / ".claude.json"
        conf.write_text(json.dumps({"projects": {str(folder): {"mcpServers": {
            "secret": {"type": "http", "url": "https://example.invalid/mcp", "headers": {"Authorization": TOKEN}}}}}}))
        self.tasks("mcp", "--json", "--on", "secret", "--", "Nightdrive")
        return folder

    def test_config_off_the_command_line_and_private_files(self):
        self.with_server()
        # A runs folder from before, as the umask made it: narrowed on the next turn
        self.runs().mkdir(parents=True, exist_ok=True)
        os.chmod(self.runs(), 0o755)
        log = self.fakes()
        self.env["NIGHTDRIVE_TASKS_KEEP_EVENTS"] = "1"      # cut at every turn
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        call = self.calls(log, 1)[0]
        a = call["argv"]
        self.assertFalse([x for x in a if "not-a-real-token" in x], a)
        given = Path(a[a.index("--mcp-config") + 1])
        self.assertEqual(given.parent, self.runs())
        self.assertEqual(call["mcp"]["mcpServers"]["secret"]["headers"]["Authorization"], TOKEN)   # Claude read it
        self.until(lambda: not given.exists())             # gone with the turn

        self.assertEqual(mode(self.runs()), 0o700)
        files = [p for p in self.runs().iterdir() if p.is_file()]
        self.assertTrue(any(p.name == f"{sid}.jsonl" for p in files))
        self.assertEqual({p.name: mode(p) for p in files if mode(p) & 0o077}, {})

        # The next turns: the events hold the last turns only, and the session goes on from its conversation
        self.tasks("say", "1", "SECOND")
        self.ended(sid, 1)
        self.until(lambda: len(self.calls(log, 2)) >= 2)
        self.tasks("say", "1", "THIRD")
        self.until(lambda: [e for e in self.events(sid) if e.get("prompt") == "THIRD"])
        self.ended(sid, 1)
        calls = self.calls(log, 3)
        self.assertIn("--resume", calls[2]["argv"])
        turns = [e for e in self.events(sid) if e.get("type") == "nightdrive_turn"]
        # The turn before a new one stays (its end, while the new one starts); the first is gone
        self.assertEqual([t["prompt"] for t in turns], ["SECOND", "THIRD"])
        self.assertEqual(self.tasks("runs", "--json")[sid]["status"], "done")
        self.assertEqual({p.name: mode(p) for p in self.runs().iterdir() if p.is_file() and mode(p) & 0o077}, {})

    def prune(self):
        p = subprocess.run([sys.executable, "-I", "-c", f"import sys, json; sys.path.insert(0, {str(HERE)!r}); "
                            "import prune; print(json.dumps(prune.run()))"],
                           capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_prune(self):
        self.project()
        self.fakes()
        kept = self.tasks("start", "--json", "1")["session"]
        self.ended(kept, 1)
        self.tasks("add", "--list", "Nightdrive", "--", "Gone")
        gone = self.tasks("start", "--json", "2")["session"]
        self.ended(gone, 1)
        self.tasks("add", "--list", "Nightdrive", "--", "Trashed")
        trashed = self.tasks("start", "--json", "3")["session"]
        self.ended(trashed, 1)
        self.tasks("trash", "3")                                    # to the trash: its session may come back
        tasks = Path(self.env["NIGHTDRIVE_TASKS_DIR"])
        for f in tasks.rglob("*.ics"):
            if gone in f.read_text():
                f.unlink()                                          # deleted for good (a sync, the trash emptied)
        # Big events, all a month and more untouched
        for sid in (kept, gone, trashed):
            ev = self.runs() / f"{sid}.jsonl"
            ev.write_text(json.dumps({"type": "nightdrive_turn", "prompt": "old", "at": 1}) + "\n"
                          + "x" * 600_000 + "\n" + ev.read_text())
        old = time.time() - 40 * 86400
        for p in self.runs().iterdir():
            os.utime(p, (old, old))

        out = self.prune()
        self.assertEqual(out["removed"], [gone])
        self.assertEqual(sorted(out["trimmed"]), sorted([kept, trashed]))
        self.assertEqual([p.name for p in self.runs().iterdir() if p.name.startswith(gone)], [])
        for sid in (kept, trashed):
            ev = self.runs() / f"{sid}.jsonl"
            self.assertLess(ev.stat().st_size, 10_000)
            self.assertAlmostEqual(ev.stat().st_mtime, old, delta=2)        # its age kept
            self.assertEqual([e.get("prompt") for e in self.events(sid) if e.get("type") == "nightdrive_turn"],
                             [self.events(sid)[0]["prompt"]])
            self.assertTrue((self.runs() / f"{sid}.settings.json").exists())
        self.assertEqual(self.tasks("runs", "--json")[kept]["status"], "done")
        self.assertEqual(self.prune(), {"trimmed": [], "removed": []})    # nothing more

    def test_prune_keeps_what_a_task_names_and_removes_nothing_unsure(self):
        self.project()
        self.fakes()
        asked = self.tasks("start", "--json", "1")["session"]
        self.ended(asked, 1)
        # Set aside as an Ask's once the work began (work.set_aside): the thread still shows it
        for f in Path(self.env["NIGHTDRIVE_TASKS_DIR"]).rglob("*.ics"):
            if asked in f.read_text():
                f.write_text(f.read_text().replace("X-NIGHTDRIVE-SESSION:", "X-NIGHTDRIVE-ASKED:"))
        old = time.time() - 40 * 86400
        for p in self.runs().iterdir():
            os.utime(p, (old, old))
        self.assertEqual(self.prune()["removed"], [])
        # A tasks folder that can't be read (a mount not up): every session would read as an orphan
        tasks = Path(self.env["NIGHTDRIVE_TASKS_DIR"])
        tasks.rename(tasks.with_name("away"))
        self.assertEqual(self.prune()["removed"], [])
        self.assertTrue((self.runs() / f"{asked}.json").exists())

    def test_prune_once_a_day(self):
        self.project()
        self.fakes()
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        stamp = self.runs() / ".pruned"
        self.assertTrue(stamp.exists())                 # the first launch only marks the day
        self.assertEqual(mode(stamp), 0o600)


class Host(unittest.TestCase):
    """The runs folder on another computer (remote_agent.py): sessions untouched for a month go, a running one and the
    one launching stay; the folder is narrowed to 0700"""

    def test_old_sessions_go(self):
        import tempfile
        import private
        import remote_agent
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d) / "remote-runs"
            runs.mkdir(mode=0o755)
            os.chmod(runs, 0o755)
            was, remote_agent.RUNS = remote_agent.RUNS, runs
            self.addCleanup(setattr, remote_agent, "RUNS", was)
            old = time.time() - 40 * 86400
            for sid in ("old", "launching", "running", "new"):
                for suffix in (".json", ".jsonl", ".calls.jsonl"):
                    (runs / f"{sid}{suffix}").write_text("{}\n")
                (runs / f"{sid}.results").mkdir()
            (runs / "running.pid").write_text(f"{os.getpid()}\n")
            for p in runs.iterdir():
                if not p.name.startswith("new"):
                    os.utime(p, (old, old))
            alive = remote_agent.alive
            remote_agent.alive = lambda f: os.getpid() if f.name == "running.pid" else alive(f)
            self.addCleanup(setattr, remote_agent, "alive", alive)
            private.folder(runs)
            remote_agent.drop_old_sessions("launching")
            self.assertEqual(mode(runs), 0o700)
            self.assertEqual(sorted({p.name.split(".")[0] for p in runs.iterdir()}), ["launching", "new", "running"])


class Places(unittest.TestCase):
    def test_new_host_files_start_the_mirror_over(self):
        """remote_agent.launch says fresh when the host has none of the session's files: the mirror's places in them
        go back to 0, its place in Claude Code's transcript (the same file there) stays"""
        import tempfile
        import remote
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.mirror.json"
            f.write_text(json.dumps({"events": 900, "transcript": 5000, "calls": 200, "taken": 3, "returned": 1,
                                     "seen": 3, "pid": 1}))
            files = remote.files
            remote.files = lambda sid: dict(files(sid), mirror=f)
            self.addCleanup(setattr, remote, "files", files)
            remote.forget_places("s")
            self.assertEqual(json.loads(f.read_text()), {"events": 0, "transcript": 5000, "calls": 0, "taken": 0,
                                                         "returned": 0, "seen": 0, "pid": 1})
            self.assertEqual(mode(f), 0o600)

    def test_user_umask_for_what_works_for_them(self):
        import private
        p = subprocess.run([sys.executable, "-I", "-c", f"import os, sys; sys.path.insert(0, {str(HERE)!r}); "
                            "os.umask(0o002); import private; private.umask(); "
                            "print(oct(private.user_umask()), oct(os.umask(0)))"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.stdout.split(), ["0o2", "0o77"], p.stderr)
        self.assertIsNotNone(private.user_umask())


if __name__ == "__main__":
    unittest.main()
