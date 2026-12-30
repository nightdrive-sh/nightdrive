#!/usr/bin/env python3
"""Tasks' data (app/PLAN.md): `python3 plugins/tasks/lib/work_test.py`. A task gets a number and is found by
it, goes inside another, a project has a folder, and Do task runs a turn of the session it records inside Tasks
(runs.py, turn.py), in that folder, with a fake Claude."""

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
# s: how long a condition or a command is waited for. Only a hang meets it: a wait ends as soon as its condition comes,
# and on a busy machine one `tasks` command has taken seconds (#5839)
HANG = 90


def turns_end(home, n):
    """How many of the fake Claude's turns may end: the next one works until this is raised (or a Stop). A test that
    does things while a turn runs says so itself, where a turn of FAKE_SLEEP seconds ended before them on a busy
    machine (#5839). Whole at once: the fake reads it all the while"""
    tmp = home / "turns_end.new"
    tmp.write_text(str(n))
    tmp.replace(home / "turns_end")


def linger(home, on):
    """While on, a fake Claude whose stdin has closed doesn't end yet"""
    if on:
        (home / "linger").touch()
    else:
        (home / "linger").unlink(missing_ok=True)


def settle(home, wait=15):
    """Wait for the processes a test started in its home (turn.py, the fake Claude, their git) to end, and stop
    any left: a run started last still writes its events and transcript there after the test's own calls have
    returned, and under load the home's removal then met a folder being written in (#4037)."""
    want = f"HOME={home}".encode()

    def left():
        pids = []
        for d in os.listdir("/proc"):
            try:
                if d.isdigit() and int(d) != os.getpid() and want in open(f"/proc/{d}/environ", "rb").read().split(b"\0"):
                    pids.append(int(d))
            except OSError:
                pass                    # gone, or not ours to read
        return pids

    for sig, seconds in ((None, wait), (15, 3), (9, 3)):
        pids = left()
        for pid in pids if sig else ():
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        for _ in range(int(seconds * 20)):
            if not pids:
                return
            time.sleep(0.05)
            pids = left()


class Work(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"))

    def tearDown(self):
        for f in ("turns_end", "linger"):       # a turn still held ends by itself
            (self.home / f).unlink(missing_ok=True)
        settle(self.home)
        self.tmp.cleanup()

    def tasks(self, *argv, ok=True, stdin=None):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=HANG, input=stdin)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout) if "--json" in argv else p.stdout
        return p

    def test_numbers_and_parent(self):
        a = self.tasks("add", "--json", "--list", "Nightdrive", "--", "Redesign Tasks")
        b = self.tasks("add", "--json", "--parent", "#1", "--", "Thick rows")
        self.assertEqual((a["number"], b["number"]), (1, 2))
        self.assertEqual(b["parent"], a["id"])
        self.assertEqual(b["list"], "Nightdrive")          # inside a task: in its list
        shown = self.tasks("show", "--json", "1")
        self.assertEqual([t["number"] for t in shown["tasks"]], [2])
        self.tasks("edit", "--json", "--parent", "", "2")
        self.assertEqual(self.tasks("show", "--json", "#1")["tasks"], [])
        self.assertIn("No task #9", self.tasks("show", "9", ok=False).stderr)
        self.assertIn("inside itself", self.tasks("edit", "--parent", "1", "1", ok=False).stderr)
        # Nor inside a task inside it, at any depth: the two would be inside each other (#4125's paste)
        self.tasks("add", "--json", "--parent", "#2", "--", "Thicker")
        self.tasks("edit", "--json", "--parent", "1", "2")
        self.assertIn("a task inside it", self.tasks("edit", "--parent", "3", "1", ok=False).stderr)

    def test_note_file(self):
        self.tasks("add", "--", "Plan me")
        self.tasks("edit", "--note-file", "-", "1", stdin="# Plan\n\n- [ ] one\n")
        self.assertEqual(self.tasks("show", "--json", "1")["note"], "# Plan\n\n- [ ] one")

    # Claude Code replaced by one that writes down how it was called, a row for each message it is given on stdin
    # (stream-json, as turn.py gives them: its prompt appended to argv, where a command line's would be), starts the
    # conversation's transcript (so the next turn resumes it), takes FAKE_SLEEP seconds before its result (or until
    # turns_end lets it end), and with
    # FAKE_BACKGROUND leaves a command running that many seconds after its first turn, as a run_in_background Bash
    # does (#4009): it takes messages meanwhile, and when the command ends starts a turn of its own to say so
    def fake_claude(self):
        fake = self.home / "claude"
        log = self.home / "calls.jsonl"
        fake.write_text(f"""#!{sys.executable}
import json, os, sys, time, pathlib, queue, threading
a = sys.argv[1:]
if a == ["--help"]:         # system_prompt.knows_flag; FAKE_OLD: a Claude Code from before the flag
    print("  --system-prompt <prompt>" + ("" if os.environ.get("FAKE_OLD") else "\\n  --system-prompt-snapshot <on|off>"))
    sys.exit()
if os.environ.get("FAKE_OLD") and "--system-prompt-snapshot" in a:
    sys.exit("error: unknown option '--system-prompt-snapshot'")
sid = a[a.index("--resume") + 1] if "--resume" in a else a[a.index("--session-id") + 1]
t = pathlib.Path(os.environ["HOME"], ".claude/projects/-x", sid + ".jsonl")
t.parent.mkdir(parents=True, exist_ok=True)
bg = float(os.environ.get("FAKE_BACKGROUND", "0"))
# The MCP servers it was given, read from their file as it starts, as Claude Code does (#4707: a path, not the JSON)
mcp = json.load(open(a[a.index("--mcp-config") + 1])) if "--mcp-config" in a else None
lines = queue.Queue()
threading.Thread(target=lambda: [lines.put(l) for l in sys.stdin] + [lines.put(None)], daemon=True).start()
def say(o):
    print(json.dumps(o), flush=True)
def held():         # turns_end: this turn, the log's last, may not end yet
    try:
        may = int(open({str(self.home / "turns_end")!r}).read())
    except FileNotFoundError:
        return False
    return len(open({str(log)!r}).readlines()) > may
later = []          # what came on stdin during a turn and isn't a message for it: the main loop's, in order
def turn(prompt):
    if prompt is not None:
        open({str(log)!r}, "a").write(json.dumps({{"argv": a + ["--", prompt], "cwd": os.getcwd(), "task": os.environ.get("NIGHTDRIVE_TASK"), "pm": os.environ.get("NIGHTDRIVE_PM"), "connectors": os.environ.get("ENABLE_CLAUDEAI_MCP_SERVERS", "unset"), "compact": os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "unset"), "chat": os.environ.get("NIGHTDRIVE_CHAT"), "mcp": mcp, "conf": os.environ.get("CLAUDE_CONFIG_DIR"), "pid": os.getpid()}}) + "\\n")
        if "--replay-user-messages" in a:
            say({{"type": "user", "isReplay": True, "message": {{"role": "user", "content": prompt}}}})
    t.open("a").write(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "ok"}}]}}}}) + "\\n")
    # As Claude Code (#4308): a message given while the turn works is read in at its next step (FAKE_STEP s apart,
    # FAKE_SLEEP in all), replayed, written where it was read (a queued_command) and answered in the same turn
    end = time.monotonic() + float(os.environ.get("FAKE_SLEEP", "0"))
    step = float(os.environ.get("FAKE_STEP", "0")) or None
    got = []
    while (hold := held()) or time.monotonic() < end:
        nxt = time.monotonic() + (step or 0.1) if hold else min(end, time.monotonic() + step) if step else end
        while time.monotonic() < nxt:
            try:
                l = lines.get(timeout=max(0.01, nxt - time.monotonic()))
            except queue.Empty:
                continue
            m = json.loads(l) if l else None
            if m and m.get("type") == "user" and not later and not os.environ.get("FAKE_NO_ABSORB"):
                got.append(m["message"]["content"])
            else:
                later.append(l)
        for g in got:
            say({{"type": "user", "isReplay": True, "message": {{"role": "user", "content": g}}}})
            t.open("a").write(json.dumps({{"type": "attachment", "attachment": {{"type": "queued_command", "prompt": g, "commandMode": "prompt"}}}}) + "\\n")
            t.open("a").write(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "Heard: " + g}}]}}}}) + "\\n")
            say({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "Heard: " + g}}]}}}})
            open({str(log.with_name("absorbed.jsonl"))!r}, "a").write(json.dumps(g) + "\\n")
        got = []
    say({{"type": "result", "result": "ok"}})
ends, eof = None, False
while not eof or ends:
    try:
        line = later.pop(0) if later else lines.get(timeout=max(0.01, ends - time.monotonic()) if ends else None)
    except queue.Empty:
        line = ""
    if line is None:
        eof = True                   # as Claude Code: it waits for its background command before it ends
    elif line:
        m = json.loads(line)
        if m.get("type") == "user":
            if bg and ends is None:      # started within the turn, so before its result
                ends = time.monotonic() + bg
                say({{"type": "system", "subtype": "background_tasks_changed", "tasks": [{{"task_id": "b1", "description": "Serve",
                    "task_type": os.environ.get("FAKE_BACKGROUND_TYPE", "local_bash"), "start_time": int(time.time() * 1000)}}]}})
            turn(m["message"]["content"])
        elif m.get("type") == "control_request":
            open({str(log.with_name("controls.jsonl"))!r}, "a").write(json.dumps(m["request"]) + "\\n")
    if ends and time.monotonic() >= ends:
        ends, bg = 0, 0
        say({{"type": "system", "subtype": "background_tasks_changed", "tasks": []}})
        say({{"type": "system", "subtype": "init"}})
        turn(None)
while os.path.exists({str(self.home / "linger")!r}):   # as Claude Code, a moment to end once its stdin closes
    time.sleep(0.05)
""")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_CLAUDE"] = str(fake)
        return log

    def calls(self, log, n):
        end = time.monotonic() + HANG
        while True:
            # Only the rows written whole: a long prompt's goes to the file in parts, and a look came in between (#6167)
            rows = [json.loads(l) for l in log.read_text().rpartition("\n")[0].splitlines()] if log.exists() else []
            if len(rows) >= n:
                return rows
            if time.monotonic() > end:
                break
            time.sleep(0.1)
        self.fail(f"Claude was called {len(rows)} times, not {n}")

    def until(self, test, wait=HANG):
        end = time.monotonic() + wait
        while True:
            out = test()
            if out:
                return out
            if time.monotonic() > end:
                break
            time.sleep(0.1)
        self.fail("Never happened")

    def project(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Redesign Tasks")
        self.assertIn("no folder", self.tasks("start", "1", ok=False).stderr)
        project = self.home / "dotfiles"
        project.mkdir()
        self.tasks("folder", "Nightdrive", str(project))
        return project

    def test_a_turn_inside_tasks(self):
        project = self.project()
        log = self.fake_claude()
        out = self.tasks("start", "--json", "--plan", "1")
        first = self.calls(log, 1)[0]
        a = first["argv"]
        self.assertEqual((first["cwd"], first["task"]), (str(project), "1"))
        self.assertEqual(a[a.index("--session-id") + 1], out["session"])
        self.assertEqual(a[a.index("-n") + 1], "#1 Redesign Tasks")
        self.assertEqual(a[a.index("--permission-mode") + 1], "plan")
        self.assertEqual(a[a.index("--output-format") + 1], "stream-json")
        self.assertIn("Plan task #1", a[-1])
        self.assertEqual(self.tasks("show", "--json", "1")["session"], out["session"])
        done = self.until(lambda: (r := self.tasks("runs", "--json").get(out["session"])) and r["status"] and r)
        self.assertEqual((done["status"], done["running"]), ("done", False))
        # An answer after a plan's turn: the next turn resumes it, still in plan mode
        self.assertFalse(self.tasks("say", "--json", "1", "Yes, like that")["queued"])
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual((a[a.index("--resume") + 1], a[-1]), (out["session"], "Yes, like that"))
        self.assertEqual(a[a.index("--permission-mode") + 1], "plan")

    def test_a_task_added_from_a_run_runs_in_its_worktree(self):
        """#4919: #4729's run added #4918 without a list; it went to the default list, whose folder is ~/Projects,
        and its run started there. Added from a run, a task goes to the run's task's list, and runs in its worktree."""
        project = self.project()
        for argv in (("init", "-q", "-b", "dev"), ("-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                                    "commit", "-q", "--allow-empty", "-m", "first")):
            subprocess.run(["git", *argv], cwd=project, check=True, env=self.env)
        self.env["NIGHTDRIVE_TASK"] = "1"           # in #1's run
        added = self.tasks("add", "--json", "--", "Found along the way")
        named = self.tasks("add", "--json", "--list", "Elsewhere", "--", "Named")
        del self.env["NIGHTDRIVE_TASK"]
        plain = self.tasks("add", "--json", "--", "From the user")
        self.assertEqual((added["list"], named["list"], plain["list"]), ("Nightdrive", "Elsewhere", "Tasks"))
        log = self.fake_claude()
        self.tasks("start", "--json", str(added["number"]))
        wt = self.home / f".local/share/nightdrive/worktrees/dotfiles-{added['number']}"
        self.assertEqual(self.calls(log, 1)[0]["cwd"], str(wt))
        branch = subprocess.run(["git", "branch", "--show-current"], cwd=wt, capture_output=True, text=True)
        self.assertEqual(branch.stdout.strip(), f"task/{added['number']}")
        # A run started with a folder of its own (a Companion task on this list) doesn't give its list
        sid = self.tasks("start", "--json", "1")["session"]
        elsewhere = self.home / "companion"
        elsewhere.mkdir()
        subprocess.run([sys.executable, "-c", f"import runs; runs.remember({sid!r}, dir={str(elsewhere)!r})"],
                       cwd=HERE, env=self.env, check=True)
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.assertEqual(self.tasks("add", "--json", "--", "From elsewhere")["list"], "Tasks")
        del self.env["NIGHTDRIVE_TASK"]

    def test_written_while_running_waits_and_stop_ends_it(self):
        self.project()
        log = self.fake_claude()
        turns_end(self.home, 0)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.assertTrue(self.tasks("say", "--json", "1", "One more thing")["queued"])
        self.assertEqual(self.tasks("runs", "--json")[sid]["queued"], 1)
        # In the thread at once (#3926): the running turn's prompt (the fake says no init line) and the queued one
        said = [(l["pending"], l["text"][:14]) for l in self.tasks("thread", "--json", "1")["thread"] if l.get("pending")]
        self.assertEqual(said, [("sent", "Do task #1: Re"), ("queued", "One more thing")])
        self.assertIn("> [queued] One more thing", self.tasks("thread", "1"))
        self.assertIn("turn running", self.tasks("terminal", "1", ok=False).stderr)
        turns_end(self.home, 1)
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual((a[a.index("--resume") + 1], a[-1]), (sid, "One more thing"))
        self.assertEqual(a[a.index("--permission-mode") + 1], "auto")
        r = self.until(lambda: (r := self.tasks("runs", "--json")[sid]) and r["running"] and r)
        # A running turn's start, for Running's duration (#3899): now, in ms
        self.assertLess(abs(r["started"] / 1000 - time.time()), 60)
        self.tasks("stop", "1")
        r = self.until(lambda: (r := self.tasks("runs", "--json")[sid]) and not r["running"] and r)
        self.assertEqual((r["status"], r["started"]), ("cancelled", 0))
        self.assertIn("no turn running", self.tasks("stop", "1", ok=False).stderr)

    def test_queued_shows_until_its_turn_begins(self):
        # The turn ends with a message queued: Claude Code takes a moment to end before a new one starts with it, and
        # all along the thread shows it, Queued, then sent (#4132: it was taken at the result, gone until then)
        self.project()
        log = self.fake_claude()
        turns_end(self.home, 0)
        linger(self.home, True)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.assertTrue(self.tasks("say", "--json", "1", "One more thing")["queued"])
        events = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.jsonl"

        def ended():
            return events.read_text().count('"nightdrive_end"')

        def shown():
            return [(l.get("pending"), l["text"]) for l in self.tasks("thread", "--json", "1")["thread"]
                    if l["text"] == "One more thing"]
        self.assertEqual(shown(), [("queued", "One more thing")])
        turns_end(self.home, 1)
        self.until(lambda: ended() == 1)
        # Between the turns, while the first Claude ends
        self.assertEqual(shown(), [("queued", "One more thing")])
        self.assertEqual(events.read_text().count('"nightdrive_turn"'), 1)
        linger(self.home, False)
        for _ in range(100):        # as the next one starts with it: always there, once
            self.assertEqual(len(shown()), 1, f"after {ended()} ended turns")
            if events.read_text().count('"nightdrive_turn"') == 2:
                break
        self.assertEqual(self.calls(log, 2)[1]["argv"][-1], "One more thing")

    def test_runs_in_the_sessions_bar(self):
        # As claude-sessions' rows: no window, the task's number; a finished turn stays while the task is open
        self.project()
        log = self.fake_claude()
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.until(lambda: self.tasks("runs", "--json")[sid]["status"])
        rows = self.tasks("runs", "--sessions", "--json")
        self.assertEqual([(r["address"], r["task"], r["id"], r["status"], r["name"]) for r in rows],
                         [("", 1, sid, "idle", "#1 Redesign Tasks")])
        self.tasks("done", "1")
        self.assertEqual(self.tasks("runs", "--sessions", "--json"), [])

    def test_an_answer_clears_waiting(self):
        """#4053: the user's message to a task's session answers what it said the task waits for, and a waiting it
        set on another task (waiting_by); one set by another session stays"""
        self.project()
        log = self.fake_claude()
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        self.until(lambda: self.tasks("runs", "--json")[sid]["status"])
        self.tasks("add", "--", "Its commit")
        self.tasks("add", "--", "Someone else's")
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.tasks("edit", "--waiting", "Try or land", "1")
        self.tasks("edit", "--waiting", "The commit waits for your yes", "2")
        self.env["NIGHTDRIVE_TASK"] = "9"
        self.tasks("edit", "--waiting", "Pick one", "3")
        del self.env["NIGHTDRIVE_TASK"]
        self.assertEqual(self.tasks("show", "--json", "2")["waiting_by"], 1)
        self.tasks("say", "1", "Land it")
        self.calls(log, 2)
        self.assertEqual([self.tasks("show", "--json", n)["waiting"] for n in "123"], ["", "", "Pick one"])

    def test_allow_and_deny_from_the_page(self):
        # permit.py as Claude Code runs it for a turn: it asks, the window answers with `permit`, Claude hears it
        self.project()
        log = self.fake_claude()
        turns_end(self.home, 0)                            # a turn running, as a question only lives in one
        sid = self.tasks("start", "--json", "1")["session"]
        self.calls(log, 1)
        runs = Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"
        mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), sid], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, env={**self.env, "NIGHTDRIVE_RUNS": str(runs)})
        def rpc(mid, method, params):
            mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params}) + "\n")
            mcp.stdin.flush()
        rpc(1, "initialize", {"protocolVersion": "2025-06-18"})
        self.assertNotIn("instructions", json.loads(mcp.stdout.readline())["result"])
        self.tasks("edit", "--waiting", "Allow it?", "1")
        for mid, answer in ((2, "allow"), (3, "deny")):
            rpc(mid, "tools/call", {"name": "ask", "arguments": {"tool_name": "Bash", "input": {"command": "rm x"}}})
            ask = self.until(lambda: self.tasks("runs", "--json")[sid]["ask"])
            self.assertEqual((ask["tool"], ask["input"]), ("Bash", {"command": "rm x"}))
            self.tasks("permit", "1", answer)
            verdict = json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])
            self.assertEqual(verdict["behavior"], answer)
            if answer == "allow":
                self.assertEqual(verdict["updatedInput"], {"command": "rm x"})
        self.assertIsNone(self.tasks("runs", "--json")[sid]["ask"])
        self.assertEqual(self.tasks("show", "--json", "1")["waiting"], "")     # answered (#4053)
        self.assertIn("isn't asking", self.tasks("permit", "1", "allow", ok=False).stderr)
        mcp.stdin.close()
        mcp.wait(timeout=10)
        self.tasks("stop", "1")

    def test_thread_from_the_transcript(self):
        self.tasks("add", "--", "Talk")
        sid = "0b0b0b0b-1111-2222-3333-444444444444"
        ics = next((self.home / "tasks").glob("*/*.ics"))
        ics.write_text(ics.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{sid}\r\nEND:VTODO"))
        folder = self.home / ".claude/projects/-home-x"
        folder.mkdir(parents=True)
        lines = [{"type": "user", "message": {"content": "Do task #1"}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done it.\n✅ Talked"}]}}]
        (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
        thread = self.tasks("thread", "--json", "1")["thread"]
        self.assertEqual([t["role"] for t in thread], ["user", "assistant"])
        self.assertEqual(self.tasks("show", "--json", "1")["last"], "✅ Talked")

    def test_last_line_kept_until_the_transcript_changes(self):
        """#3956: `list` keeps each session's last line on disk by its transcript's size and time, and reads it
        again once the transcript has grown"""
        self.tasks("add", "--", "Talk")
        sid = "0c0c0c0c-1111-2222-3333-444444444444"
        ics = next((self.home / "tasks").glob("*/*.ics"))
        ics.write_text(ics.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{sid}\r\nEND:VTODO"))
        folder = self.home / ".claude/projects/-home-x"
        folder.mkdir(parents=True)
        said = lambda text: json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
        path = folder / f"{sid}.jsonl"
        path.write_text(said("First.") + "\n")
        last = lambda: self.tasks("list", "--json", "--view", "all")["tasks"][0]["last"]
        self.assertEqual(last(), "First.")
        kept = json.loads((self.home / "state/nightdrive/tasks/last-lines.json").read_text())
        self.assertEqual(kept[str(path)][2], "First.")
        with path.open("a") as f:
            f.write(said("Then this.") + "\n")
        self.assertEqual(last(), "Then this.")

    def test_thread_whole_after_a_restart(self):
        """#3917: the whole conversation, though a turn's long requests and many steps come after its start, from a
        worktree run's own projects folder, with a question and its answer as said"""
        self.tasks("add", "--", "Long")
        sid = "0c0c0c0c-1111-2222-3333-444444444444"
        ics = next((self.home / "tasks").glob("*/*.ics"))
        ics.write_text(ics.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{sid}\r\nEND:VTODO"))
        folder = self.home / ".claude/projects/-home-x--local-share-nightdrive-worktrees-x-1"
        folder.mkdir(parents=True)
        ask = {"questions": [{"question": "Commit it?", "header": "Commit",
                              "options": [{"label": "Commit"}, {"label": "Not yet"}]}]}
        lines = [{"type": "user", "message": {"content": "Do task #1"}},
                 {"type": "api-request-blob", "blob": "x" * (2 * 1024 * 1024)}]
        for i in range(80):
            lines += [{"type": "assistant", "message": {"content": [
                          {"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": f"step {i}"}}]}},
                      {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}"}]}}]
        lines += [{"type": "assistant", "message": {"content": [
                      {"type": "tool_use", "id": "q", "name": "AskUserQuestion", "input": ask}]}},
                  {"type": "user", "toolUseResult": {"questions": ask["questions"], "answers": {"Commit it?": "Commit"}},
                   "message": {"content": [{"type": "tool_result", "tool_use_id": "q",
                                            "content": 'Your questions have been answered: "Commit it?"="Commit".'}]}}]
        (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
        thread = self.tasks("thread", "--json", "1")["thread"]
        said = [(t["role"], t["text"]) for t in thread if t["kind"] == "text"]
        self.assertEqual(said, [("user", "Do task #1"),
                                ("assistant", "**Commit**: Commit it?\n\n- Commit\n- Not yet"),
                                ("user", "Commit")])
        self.assertEqual(len([t for t in thread if t["kind"] == "tool"]), 80)


if __name__ == "__main__":
    unittest.main()
