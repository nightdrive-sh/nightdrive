#!/usr/bin/env python3
"""A project on another computer (#4203, remote.py): `.github/ci/check.py --test plugins/tasks/lib/remote_test.py`.
HOST:PATH is told from a folder here; the bundle a host gets runs alone (permit.py answers MCP from it); a run goes
to the host and is mirrored back (its events, its transcript as the thread, its end), a message written while it
runs reaches it and leaves the queue here, and the host's queue copy is written only once all taken is seen.

"ssh" here is a stand-in that runs the command on this computer, in the test's home (the real thing was tried over
ssh by hand: README › On another computer), and Claude Code is work_test.py's fake."""
import io
import json
import os
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zlib
import base64
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import work_test  # noqa: E402

FAKE_SSH = f"""#!{sys.executable}
import os, sys
a = sys.argv[1:]
while a and a[0] in ("-o", "-t"):
    a = a[1 if a[0] == "-t" else 2:]
a = a[1:] if a[:1] == ["--"] else a
host, cmd = a[0], a[1]
if host == "nowhere":
    sys.stderr.write("ssh: Could not resolve hostname nowhere\\n")
    sys.exit(255)
os.environ["FAKE_HOST"] = host
os.execvp("sh", ["sh", "-c", cmd])
"""


class Parse(unittest.TestCase):
    def test_host_path(self):
        import remote
        self.assertEqual(remote.parse("server:~/Projects/x"), ("server", "~/Projects/x"))
        self.assertEqual(remote.parse("jari@mac.local:/Users/jari/app"), ("jari@mac.local", "/Users/jari/app"))
        for here in ("/home/x/dotfiles", "~/dotfiles", "./x:y", "", "host:", "a/b:c"):
            self.assertIsNone(remote.parse(here), here)
        # A host that is an ssh option isn't one (#4709), and ssh is told where its options end
        self.assertIsNone(remote.parse("-oProxyCommand=touch$IFS/tmp/x:/srv"))
        self.assertEqual(remote.ssh_argv("server")[-3:-1], ["--", "server"])
        hint = remote.terminal_hint("server:~/my app", "s1").split("`")[1]
        self.assertEqual(shlex.split(hint), ["ssh", "-t", "server", "cd ~/'my app' && claude --resume s1"])
        for where, cd in (("server:~", "cd ~"), ("server:~bob/x y", "cd ~bob/'x y'"), ("server:/srv/a", "cd /srv/a")):
            hint = remote.terminal_hint(where, "s1").split("`")[1]
            self.assertEqual(shlex.split(hint)[-1], cd + " && claude --resume s1")

    def test_remote_spec_leaves_this_computers_paths(self):
        import remote
        spec = {"sid": "s", "number": 3, "name": "#3 x", "mode": "do", "prompt": "hi", "dir": "h:/srv/app",
                "mcp": {"nightdrive": {}}, "claude": "/home/me/.local/bin/claude",
                "env": {"CLAUDE_CONFIG_DIR": "/home/me/.claude-work", "NIGHTDRIVE_TASKS_DIR": "/home/me/t",
                        "NIGHTDRIVE_TASKS_PERMISSION_MODE": "default", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}}
        out = remote.remote_spec(spec)
        self.assertEqual((out["dir"], out["mcp"], out["claude"]), ("/srv/app", None, ""))
        self.assertEqual(out["env"], {"NIGHTDRIVE_TASKS_PERMISSION_MODE": "default",
                                      "ENABLE_CLAUDEAI_MCP_SERVERS": "false"})


class Bundle(unittest.TestCase):
    def test_runs_alone(self):
        """What a host is given is all permit.py needs: unpacked by itself, it answers MCP's first calls"""
        import remote
        with tempfile.TemporaryDirectory() as d:
            _, line = remote.bundle()
            tarfile.open(fileobj=io.BytesIO(zlib.decompress(base64.b64decode(line)))).extractall(d)
            calls = "".join(json.dumps(c) + "\n" for c in (
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
            # -S: no site-packages, as on a host that has none of this computer's (python3-filelock hid a
            # config/mcp/filelock.py missing from the bundle, and every remote session's tool call failed)
            p = subprocess.run([sys.executable, "-S", f"{d}/plugins/tasks/lib/permit.py", "x"], input=calls, text=True,
                               capture_output=True, timeout=30, cwd=d,
                               env={"HOME": d, "PATH": os.environ.get("PATH", ""), "NIGHTDRIVE_RUNS": d})
            answers = [json.loads(l) for l in p.stdout.splitlines()]
            self.assertEqual(answers[1]["result"]["tools"][0]["name"], "ask", p.stderr)

    # turn.argv as the host's turn.py makes it, from the unpacked bundle: its flags, its MCP config and its rules
    ARGV = """import json, sys
sys.path.insert(0, "plugins/tasks/lib")
import turn
a = turn.argv({"sid": "s1", "name": "Sanoma PM", "mode": "do", "claude": "/bin/true", "dir": ".", "project": "p",
               "system": "Rules.", "remote_tools": True, "mcp": None}, False)
mcp = json.load(open(a[a.index("--mcp-config") + 1]))["mcpServers"]
print(json.dumps({"argv": a, "mcp": mcp}))
"""

    def host_argv(self, without=()):
        import remote
        with tempfile.TemporaryDirectory() as d:
            _, line = remote.bundle()
            tarfile.open(fileobj=io.BytesIO(zlib.decompress(base64.b64decode(line)))).extractall(d)
            for rel in without:
                Path(d, rel).unlink()
            p = subprocess.run([sys.executable, "-S", "-c", self.ARGV], text=True, capture_output=True, timeout=60,
                               cwd=d, env={"HOME": d, "PATH": os.environ.get("PATH", ""), "NIGHTDRIVE_RUNS": d})
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)

    def test_a_remote_start_has_tasks_tools_and_cards(self):
        """A remote run and project manager get the permission server (Allow and Deny in Tasks) and Nightdrive's
        tools for its task, both from the bundle (#5612: the permission server failed there)"""
        out = self.host_argv()
        a = out["argv"]
        self.assertEqual(a[a.index("--permission-prompt-tool") + 1], "mcp__tasks__ask")
        self.assertEqual(set(out["mcp"]), {"tasks", "nightdrive"})
        self.assertTrue(out["mcp"]["tasks"]["args"][0].endswith("plugins/tasks/lib/permit.py"))
        self.assertTrue(out["mcp"]["nightdrive"]["args"][0].endswith("plugins/tasks/lib/remote_tools.py"))
        self.assertEqual(a[a.index("--append-system-prompt") + 1], "Rules.")

    def test_a_server_that_doesnt_start_is_left_out_and_said(self):
        """Without its permission server a session starts without the prompt tool, whose absence failed every tool
        call, and its rules say what is missing and why, for Claude to tell the user"""
        out = self.host_argv(without=("config/mcp/grants.py",))
        a = out["argv"]
        self.assertNotIn("--permission-prompt-tool", a)
        self.assertEqual(set(out["mcp"]), {"nightdrive"})
        rules = a[a.index("--append-system-prompt") + 1]
        self.assertTrue(rules.startswith("Rules.\n\n"), rules)
        self.assertIn("permission server", rules)
        self.assertIn("No module named 'grants'", rules)

    def test_every_import_of_the_repo_goes_along(self):
        """Each module the bundle's files import, found as the host's Python would, is in the bundle: a list kept by
        hand missed config/mcp/grants.py (#5612)"""
        import remote
        files = set(remote.bundle_files())
        self.assertIn("config/mcp/grants.py", files)
        self.assertIn("plugins/tasks/lib/permit_check.py", files)
        self.assertFalse({f for f in files if not (remote.REPO / f).is_file()})


class Queue(unittest.TestCase):
    def test_copy_waits_for_what_was_taken(self):
        """The mirror's queue isn't written over a take it hasn't seen: the taken message would come back"""
        import remote_agent
        with tempfile.TemporaryDirectory() as d:
            remote_agent.RUNS = Path(d)
            (Path(d) / "s.taken").write_text('"first"\n')
            self.assertFalse(remote_agent.sync_queue("s", ["first", "second"], 0))
            self.assertFalse((Path(d) / "s.queue").exists())
            (Path(d) / "s.json").write_text("{}")
            self.assertTrue(remote_agent.sync_queue("s", ["second"], 1))
            self.assertEqual(remote_agent.queued("s"), ["second"])
            self.assertTrue(remote_agent.sync_queue("s", [], 1))
            self.assertFalse((Path(d) / "s.queue").exists())

    def test_a_stopped_turns_message_waits(self):
        """What a stopped turn gave back starts no turn there (#4540); a new message does, and so does what a turn that
        failed gave back"""
        import remote_agent
        for status, texts, kicks in (("cancelled", ["back"], 0), ("cancelled", ["back", "new"], 1), ("error", ["back"], 1)):
            with self.subTest(status, texts=texts), tempfile.TemporaryDirectory() as d, \
                    mock.patch.object(remote_agent, "RUNS", Path(d)), mock.patch.object(remote_agent, "kick") as kick:
                (Path(d) / "s.taken").write_text('"back"\n')
                (Path(d) / "s.returned").write_text('"back"\n')
                (Path(d) / "s.jsonl").write_text(json.dumps({"type": "nightdrive_end", "status": status}) + "\n")
                self.assertTrue(remote_agent.sync_queue("s", texts, 1))
                self.assertEqual(remote_agent.queued("s"), texts)
                self.assertEqual(kick.call_count, kicks)


class Tail(unittest.TestCase):
    def test_a_file_cut_and_grown_again_is_sent_from_its_start(self):
        """serve's tail knows a cut file by its inode and first line, even when it is already longer than the place the mirror got
        to (#4922)"""
        import remote_agent
        with tempfile.TemporaryDirectory() as d, mock.patch.object(remote_agent, "say") as say:
            f = Path(d) / "s.jsonl"
            f.write_text("one\n")
            ids = {}
            self.assertEqual(remote_agent.tail("events", f, 0, ids), 4)
            tmp = Path(d) / "new"
            tmp.write_text("two, longer\n")
            os.replace(tmp, f)
            say.reset_mock()
            self.assertEqual(remote_agent.tail("events", f, 4, ids), 12)
            self.assertEqual([c.args[0]["op"] for c in say.call_args_list], ["reset", "tail"])
            self.assertEqual(say.call_args_list[1].args[0]["at"], 0)
            # A new connection: the inode the mirror had comes in ids
            say.reset_mock()
            self.assertEqual(remote_agent.tail("events", f, 12, dict(ids)), 12)
            self.assertEqual(say.call_args_list, [])
            self.assertEqual(remote_agent.tail("events", f, 4, {"events": "1"}), 12)
            self.assertEqual(say.call_args_list[0].args[0]["op"], "reset")
            # The same inode again (ext4 gives a freed one back), its first line another turn's
            say.reset_mock()
            with open(f, "r+") as w:
                w.write("six, longer\n")
            self.assertEqual(remote_agent.tail("events", f, 4, ids), 12)
            self.assertEqual([c.args[0]["op"] for c in say.call_args_list], ["reset", "tail"])
            # A first line still being written: no identity yet, nothing reset
            g = Path(d) / "t.jsonl"
            g.write_text("half")
            say.reset_mock()
            self.assertEqual(remote_agent.tail("transcript", g, 0, ids), 0)
            self.assertEqual(say.call_args_list, [])


class Remote(unittest.TestCase):
    setUp_, tearDown_, tasks, fake_claude, calls, until = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until"))

    def setUp(self):
        self.setUp_()
        ssh = self.home / "ssh"
        ssh.write_text(FAKE_SSH)
        ssh.chmod(0o755)
        self.env.update(NIGHTDRIVE_TASKS_SSH=str(ssh), NIGHTDRIVE_MIRROR_IDLE="1")
        self.env.pop("XDG_RUNTIME_DIR", None)       # no user manager: setsid on both sides
        self.there = self.home / "srv/app"
        self.there.mkdir(parents=True)

    def tearDown(self):
        self.tearDown_()

    def runs(self):
        return self.tasks("runs", "--json")

    def test_folder(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        self.assertIn("No such folder on host", self.tasks("folder", "Nightdrive", "host:/nope", ok=False).stderr)
        self.assertIn("Couldn't reach nowhere", self.tasks("folder", "Nightdrive", "nowhere:/x", ok=False).stderr)
        self.fake_claude()
        out = self.tasks("folder", "--json", "Nightdrive", f"host:{self.there}")
        self.assertEqual((out["folder"], out["host"], out["worktree"]), (f"host:{self.there}", "host", False))
        self.assertEqual(out["claude"], self.env["NIGHTDRIVE_CLAUDE"])
        # Read again without a connection: as it was set
        self.assertEqual(self.tasks("folder", "--json", "Nightdrive")["folder"], f"host:{self.there}")

    def test_a_run_there(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "2"
        started = self.tasks("start", "--json", "1")
        self.assertEqual(started["dir"], f"host:{self.there}")
        sid = started["session"]
        first = self.calls(log, 1)[0]
        self.assertEqual(first["cwd"], str(self.there))
        self.assertIn("Do task #1", first["argv"][-1])
        self.assertNotIn("worktree", first["argv"][-1])
        self.assertTrue(self.until(lambda: self.runs().get(sid, {}).get("running")))
        runs_here = self.home / "state/nightdrive/tasks/runs"
        # Written while it runs: given to Claude there at once and read in the same turn, as here (#4308)
        self.until((runs_here / f"{sid}.live").exists)
        self.assertTrue(self.tasks("say", "--json", "1", "and more")["sent"])
        self.until(self.home.joinpath("absorbed.jsonl").exists)
        self.until(lambda: not self.runs()[sid]["running"] and self.runs()[sid]["status"] == "done")
        self.assertEqual(len(self.calls(log, 1)), 1)
        self.assertEqual((runs_here / f"{sid}.queue").read_text() if (runs_here / f"{sid}.queue").exists() else "", "")
        # The host's events and transcript, the same here; the thread from it
        there = self.home / "state/nightdrive/remote-runs"
        self.until(lambda: (runs_here / f"{sid}.jsonl").read_bytes() == (there / f"{sid}.jsonl").read_bytes())
        thread = self.tasks("thread", "--json", "1")["thread"]
        self.assertEqual([l["text"] for l in thread if l["role"] == "assistant"], ["ok", "Heard: and more"])
        self.assertIsNone(self.tasks("show", "--json", "1").get("worktree"))
        # The mirror ends with the run: nothing says it runs
        self.until(lambda: not (runs_here / f"{sid}.pid").exists())

    def test_events_cut_there_and_here(self):
        """SID.jsonl is cut to its last turns on the host too (#4922): the mirror's copy follows it, the same bytes,
        not the old file with the new one appended"""
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["NIGHTDRIVE_TASKS_KEEP_EVENTS"] = "1"      # cut at every turn
        sid = self.tasks("start", "--json", "1")["session"]
        here = self.home / "state/nightdrive/tasks/runs" / f"{sid}.jsonl"
        there = self.home / "state/nightdrive/remote-runs" / f"{sid}.jsonl"

        def prompts(f):
            return [json.loads(l).get("prompt") for l in f.read_text().splitlines() if '"nightdrive_turn"' in l]
        for n, text in ((2, "SECOND"), (3, "THIRD")):
            self.until(lambda: not self.runs()[sid]["running"] and self.runs()[sid]["status"] == "done")
            self.tasks("say", "1", text)
            self.until(lambda: len(self.calls(log, n)) >= n)
        self.until(lambda: not self.runs()[sid]["running"] and self.runs()[sid]["status"] == "done")
        self.assertEqual(prompts(there)[1:], ["THIRD"])     # the first two turns gone there
        self.until(lambda: here.exists() and here.read_bytes() == there.read_bytes())
        self.assertEqual(self.tasks("runs", "--json")[sid]["status"], "done")

    def test_a_stop_there_gives_back_what_wasnt_read(self):
        # Given to Claude there, never read in before the Stop: waiting in Tasks' queue again (turn.give_back)
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"], self.env["FAKE_STEP"] = "30", "30"
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        runs_here = self.home / "state/nightdrive/tasks/runs"
        self.until((runs_here / f"{sid}.live").exists)
        self.assertTrue(self.tasks("say", "--json", "1", "Stop now")["sent"])
        self.until((runs_here / f"{sid}.sent").exists)          # taken there, shown sent here
        self.assertEqual(self.tasks("thread", "--json", "1")["thread"][-1]["pending"], "sent")
        self.tasks("stop", "1")
        self.until(lambda: not self.runs()[sid]["running"])
        self.until(lambda: self.runs()[sid]["queued"] == 1)
        self.assertEqual(self.tasks("thread", "--json", "1")["thread"][-1]["pending"], "queued")


    def test_pasted_files_go_along(self):
        """A picture or file a message names by its path here is copied to the host first, and the message names the
        copy there (#4309): the first prompt's and one written while the turn runs; the thread shows them from here"""
        here = self.home / "here"
        here.mkdir()
        (here / "pasted 1.png").write_bytes(b"\x89PNG first")
        (here / "notes.pdf").write_bytes(b"%PDF second")
        self.tasks("add", "--list", "Nightdrive", "--note", f"Look:\n\n[Image: {here}/pasted 1.png]", "--",
                   "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "2"
        sid = self.tasks("start", "--json", "1")["session"]
        pasted = self.home / ".cache/nightdrive/pasted" / sid
        prompt = self.calls(log, 1)[0]["argv"][-1]
        copied = [f for f in pasted.iterdir() if f.name.endswith("pasted_1.png")]
        self.assertEqual(len(copied), 1, list(pasted.iterdir()))
        self.assertEqual(copied[0].read_bytes(), b"\x89PNG first")
        self.assertIn(f"[Image: {copied[0]}]", prompt)
        self.assertNotIn(str(here), prompt)
        runs_here = self.home / "state/nightdrive/tasks/runs"
        self.until((runs_here / f"{sid}.live").exists)
        self.tasks("say", "1", f"And this\n\n[File: {here}/notes.pdf]")
        self.until(self.home.joinpath("absorbed.jsonl").exists)
        got = json.loads(self.home.joinpath("absorbed.jsonl").read_text().splitlines()[0])
        pdf = next(f for f in pasted.iterdir() if f.name.endswith("notes.pdf"))
        self.assertEqual(pdf.read_bytes(), b"%PDF second")
        self.assertEqual(got, f"And this\n\n[File: {pdf}]")
        self.until(lambda: not self.runs()[sid]["running"] and self.runs()[sid]["status"] == "done")
        # Taken there, so gone from the queue here; the thread names the files here
        self.assertFalse((runs_here / f"{sid}.queue").exists() and (runs_here / f"{sid}.queue").read_text().strip())
        self.until(lambda: "notes.pdf" in json.dumps(self.tasks("thread", "--json", "1")["thread"]))
        said = json.dumps(self.tasks("thread", "--json", "1")["thread"])
        self.assertIn(f"{here}/notes.pdf", said)
        self.assertNotIn(str(pasted), said)


class Carry(unittest.TestCase):
    """remote_files.carry alone: a copy that fails says so in the message; a file not here is left as it is"""

    def test_failed_copy_and_paths_not_here(self):
        import given_files
        import remote_files
        import runs
        with tempfile.TemporaryDirectory() as d, mock.patch.object(given_files, "held", lambda who: [str(f)]):
            runs.RUNS = Path(d)
            f = Path(d, "a.png")
            f.write_bytes(b"x")

            def refuse(host, sid, paths):
                raise ValueError("Couldn't reach h over ssh: timeout")
            put, remote_files.put = remote_files.put, refuse
            try:
                out = remote_files.carry("h", "s", f"Hi\n\n[Image: {f}]\n\n[File: /not/here.pdf]")
            finally:
                remote_files.put = put
            self.assertEqual(out, "Hi\n\n[Image not copied: a.png – Couldn't reach h over ssh: timeout]"
                                  "\n\n[File: /not/here.pdf]")
            # Known again when the host gives it back
            self.assertEqual(remote_files.back("s", out), f"Hi\n\n[Image: {f}]\n\n[File: /not/here.pdf]")
            self.assertEqual(remote_files.carry("h", "s", "no files"), "no files")


if __name__ == "__main__":
    unittest.main()
