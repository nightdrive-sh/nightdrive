#!/usr/bin/env python3
"""Nightdrive's tools for a run on another computer (#4204): `.github/ci/check.py --test
plugins/tasks/lib/remote_tools_test.py`. The host's server writes a call (its files with it) and hands back the answer
that comes; a call naming the host's paths isn't made here; and over the stand-in ssh of remote_test, a call made
there while a run works reaches this computer's tasks and Inbox as that session, and its answer goes back."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import remote_test  # noqa: E402

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}


def mcp(runs, sid, *calls, cwd=None, env=None):
    """remote_tools.py given initialize and these calls: its answers by id"""
    msgs = [INIT, *({"jsonrpc": "2.0", "id": i + 2, "method": "tools/call", "params": c} for i, c in enumerate(calls))]
    p = subprocess.run([sys.executable, str(HERE / "remote_tools.py"), sid],
                       input="".join(json.dumps(m) + "\n" for m in msgs), capture_output=True, text=True, timeout=60,
                       cwd=cwd or runs, env={**os.environ, **(env or {}), "NIGHTDRIVE_RUNS": str(runs)})
    return {m["id"]: m for m in map(json.loads, p.stdout.splitlines())}


class Server(unittest.TestCase):
    def test_a_call_waits_for_its_answer(self):
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            (runs / "s.tools.json").write_text(json.dumps([{"name": "inbox_post", "inputSchema": {}}]))
            (runs / "shot.png").write_bytes(b"\x89PNG")

            def answer():
                for _ in range(100):
                    lines = (runs / "s.calls.jsonl").read_text().splitlines() if (runs / "s.calls.jsonl").exists() \
                        else []
                    if lines:
                        call = json.loads(lines[0])
                        (runs / "s.results" / f"{call['id']}.json").write_text(json.dumps(
                            {"content": [{"type": "text", "text": json.dumps(call["files"])}]}))
                        return
                    time.sleep(0.1)
            threading.Thread(target=answer, daemon=True).start()
            got = mcp(runs, "s", {"name": "inbox_post", "arguments": {"title": "t", "attachments": ["shot.png"]}},
                      {"name": "tasks_trash", "arguments": {}},
                      {"name": "inbox_post", "arguments": {"title": "t", "attachments": ["/nope.png"]}})
            self.assertEqual(json.loads(got[2]["result"]["content"][0]["text"]),
                             [{"name": "shot.png", "data": "iVBORw=="}])
            self.assertIn("Unknown tool", got[3]["result"]["content"][0]["text"])
            self.assertIn("No such file", got[4]["result"]["content"][0]["text"])
            self.assertFalse(any((runs / "s.results").iterdir()))     # taken by the call that waited

    def test_link_down(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s.tools.json").write_text(json.dumps([{"name": "tasks_done", "inputSchema": {}}]))
            got = mcp(Path(d), "s", {"name": "tasks_done", "arguments": {"id": "1"}},
                      env={"NIGHTDRIVE_REMOTE_WAIT": "0.5"})
            self.assertIn("is kept", got[2]["result"]["content"][0]["text"])

    def test_a_lone_surrogate_doesnt_end_the_server(self):
        # JSON may carry "\ud800" alone, which UTF-8 can't write: the server died of the call's line (#4709)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s.tools.json").write_text(json.dumps([{"name": "tasks_done", "inputSchema": {}}]))
            got = mcp(Path(d), "s", {"name": "tasks_done", "arguments": {"id": "\ud800"}},
                      {"name": "tasks_done", "arguments": {"id": "2"}}, env={"NIGHTDRIVE_REMOTE_WAIT": "0.3"})
            self.assertEqual(sorted(got), [1, 2, 3])
            self.assertIn("\\ud800", (Path(d) / "s.calls.jsonl").read_text())

    def test_serve_says_a_lone_surrogate_too(self):
        # The call's line goes on to the host's serve, which died writing it to its stdout (#4709)
        import io
        from unittest import mock
        import remote_agent
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.object(remote_agent.sys, "stdout", out):
            remote_agent.say({"op": "calls", "calls": [{"arguments": {"id": "\ud800"}}]})
        out.seek(0)
        self.assertEqual(json.loads(out.read())["calls"][0]["arguments"]["id"], "\ud800")


class Here(unittest.TestCase):
    def test_host_paths_arent_taken(self):
        import remote_calls
        for kind in ("open", "run"):
            got = remote_calls.apply("s", {"name": "inbox_post", "arguments": {
                "title": "t", "actions": [{"kind": kind, "label": "x", "path": "/etc", "command": "ls"}]}}, "h")
            self.assertTrue(got["isError"])
        got = remote_calls.apply("s", {"name": "inbox_post", "arguments": {"title": "t", "attachments": ["a"]}})
        self.assertIn("didn't come", got["content"][0]["text"])
        self.assertIn("isn't one of", remote_calls.apply("s", {"name": "files_trash"})["content"][0]["text"])

    def test_a_drafts_files_come_along(self):
        """mail_draft's attachments (#4294): the host's files, written under /tmp for Mail, which allows it, as the
        server is called, and gone after"""
        import remote_calls
        seen = {}

        def rpc(messages, env, cwd, timeout):
            args = messages[0]["params"]["arguments"]
            seen.update(args=args, data=Path(args["attachments"][0]).read_bytes())
            return {1: {"result": {"content": [{"type": "text", "text": "{}"}]}}}
        real, remote_calls.rpc = remote_calls.rpc, rpc
        try:
            got = remote_calls.apply("s", {"name": "mail_draft", "arguments": {"body": "Hi", "attachments": ["r.pdf"]},
                                           "files": [{"name": "r.pdf", "data": "UERG"}]}, "h")
        finally:
            remote_calls.rpc = real
        self.assertFalse(got.get("isError"), got)
        path = Path(seen["args"]["attachments"][0])
        self.assertEqual((path.name, seen["data"], path.parts[1]), ("r.pdf", b"PDF", "tmp"))
        self.assertFalse(path.exists())
        for name in ("mail_draft", "remind_add", "tasks_run"):
            self.assertIn(name, remote_calls.TOOLS)

    def test_a_run_from_there_stays_off_this_desktop(self):
        import remote_calls
        for args, says in (({"terminal": True}, "terminal opens a window"), ({"dir": "other:/srv"}, "not on other"),
                           ({"dir": "srv/app"}, "full path"), ({"dir": "/srv"}, "host isn't known")):
            with self.assertRaises(ValueError) as e:
                remote_calls.run_args({"number": "2", **args}, "h" if "host" not in says else "")
            self.assertIn(says, str(e.exception))
        self.assertEqual(remote_calls.run_args({"number": "2"}, "h"), {"number": "2"})


class Remote(remote_test.Remote):
    def test_a_run_there(self):
        pass        # remote_test's own

    def test_folder(self):
        pass

    def test_tools_there(self):
        # The tasks plugin installed in the test's home, as `nightdrive plugins installed` says so
        active = self.home / ".local/state/nightdrive/plugins.d/active"
        active.parent.mkdir(parents=True)
        active.write_text(f"tasks\t{HERE.parents[1]}\n")
        self.tasks("add", "--list", "Nightdrive", "--", "Remote work")
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "4"
        sid = self.tasks("start", "--json", "1")["session"]
        argv = self.calls(log, 1)[0]["argv"]
        servers = self.calls(log, 1)[0]["mcp"]["mcpServers"]
        self.assertTrue(servers["nightdrive"]["args"][0].endswith("remote_tools.py"))
        there = self.home / "state/nightdrive/remote-runs"
        names = [t["name"] for t in json.loads((there / f"{sid}.tools.json").read_text())]
        self.assertIn("tasks_done", names)
        self.assertIn("open_address", names)        # the browser here (#4644, remote_open_test.py)
        self.assertNotIn("files_trash", names)
        (self.there / "shot.png").write_bytes(b"\x89PNG fake")
        got = mcp(there, sid, {"name": "tasks_edit", "arguments": {"id": "1", "note_append": "From the host"}},
                  {"name": "inbox_post", "arguments": {"title": "Done there", "attachments": ["shot.png"]}},
                  {"name": "tasks_done", "arguments": {"id": "1"}}, cwd=self.there, env=self.env)
        for i in (2, 3, 4):
            self.assertFalse(got[i]["result"].get("isError"), got[i])
        shown = self.tasks("show", "--json", "1")
        self.assertIn("From the host", shown["note"])
        self.assertTrue(shown["ready"])
        inbox = subprocess.run([sys.executable, str(HERE.parents[2] / "config/inbox/cli.py"), "list", "--json"],
                               capture_output=True, text=True, env=self.env, timeout=30)
        msg = json.loads(inbox.stdout)
        msg = (msg.get("messages") if isinstance(msg, dict) else msg)[0]
        self.assertEqual(msg["title"], "Done there")
        self.assertEqual((msg["from"]["session"], msg["from"]["dir"]), (sid, f"host:{self.there}"))
        self.assertTrue(msg["from"]["name"].startswith("#1 "))
        self.assertEqual(msg.get("attachments"), 1, msg)
        # Done, and the mirror ends with the run, the calls made
        self.until(lambda: not (self.home / f"state/nightdrive/tasks/runs/{sid}.pid").exists())

    def test_a_run_started_there(self):
        """A session there (#1's) starts #2's run with tasks_run (#4294): it works on the host, in the folder given
        there, shown beside #1's in the sessions bar"""
        active = self.home / ".local/state/nightdrive/plugins.d/active"
        active.parent.mkdir(parents=True)
        active.write_text(f"tasks\t{HERE.parents[1]}\n")
        # Access allows Tasks, and its once-per-project card was allowed already for sessions here, not for this
        # host's (#4702): no desktop here to show it
        conf = self.home / ".config/nightdrive"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "claude-access.json").write_text(json.dumps(
            {"version": 2, "level": "normal", "areas": {"tasks": {"modify": "allow"}}}))
        allowed = conf / "claude-allowed.json"
        allowed.write_text(json.dumps({"version": 1, "allowed": {"tasks_run": ["Nightdrive"]}}))
        for title in ("Remote work", "Next piece"):
            self.tasks("add", "--list", "Nightdrive", "--", title)
        log = self.fake_claude()
        self.tasks("folder", "Nightdrive", f"host:{self.there}")
        self.env["FAKE_SLEEP"] = "4"
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        there = self.home / "state/nightdrive/remote-runs"
        names = [t["name"] for t in json.loads((there / f"{sid}.tools.json").read_text())]
        self.assertIn("tasks_run", names)
        self.assertIn("remind_add", names)      # the core's; mail_draft comes with Mail, not installed here
        sub = self.there / "sub"
        sub.mkdir()
        refused = mcp(there, sid, {"name": "tasks_run", "arguments": {"number": "2", "message": "Run me here."}},
                      cwd=self.there, env=self.env)[2]["result"]
        self.assertTrue(refused["isError"])
        self.assertIn("confirmation card", refused["content"][0]["text"])
        allowed.write_text(json.dumps({"version": 1, "allowed": {"tasks_run": ["Nightdrive (asked from host)"]}}))
        # A step it gives the user runs on the host (#4702): its Run here is an ssh there
        stepped = mcp(there, sid, {"name": "tasks_edit", "arguments": {"id": "2", "step": "Restart",
                                                                       "step_command": "make restart"}},
                      cwd=self.there, env=self.env)[2]["result"]
        self.assertFalse(stepped.get("isError"), stepped)
        self.assertEqual([s["cmd"] for s in self.tasks("show", "--json", "2")["steps"]], ["ssh -t host 'make restart'"])
        got = mcp(there, sid, {"name": "tasks_run", "arguments": {"number": "2", "terminal": True}},
                  {"name": "tasks_run", "arguments": {"number": "2", "dir": "elsewhere:/srv"}},
                  {"name": "tasks_run", "arguments": {"number": "2", "message": "Go on from #1.", "dir": str(sub)}},
                  cwd=self.there, env=self.env)
        self.assertTrue(got[2]["result"]["isError"])
        self.assertTrue(got[3]["result"]["isError"])
        self.assertFalse(got[4]["result"].get("isError"), got[4])
        out = json.loads(got[4]["result"]["content"][0]["text"])
        self.assertEqual(out["dir"], f"host:{sub}")
        second = self.calls(log, 2)[1]
        self.assertEqual(second["cwd"], str(sub))
        self.assertIn("Go on from #1.", second["argv"][-1])
        # The sessions bar's row: beside #1's, in the folder there
        bar = {r["id"]: r for r in self.tasks("runs", "--sessions", "--json")}
        self.assertEqual((bar[out["session"]]["openerName"], bar[out["session"]]["dir"], bar[out["session"]]["task"]),
                         ("#1 Remote work", f"host:{sub}", 2))
        for s in (sid, out["session"]):
            self.until(lambda: not (self.home / f"state/nightdrive/tasks/runs/{s}.pid").exists())
        # Begun in sub, its conversation is there: another folder can't take it (as tasks_run's dir, work.place)
        self.until(lambda: (self.home / f"state/nightdrive/tasks/runs/{out['session']}.transcript.jsonl").is_file())
        moved = self.tasks("run", "--dir", f"host:{self.there}", "2", ok=False)
        self.assertIn("Claude Code finds the conversation only there", moved.stderr)


if __name__ == "__main__":
    unittest.main()
