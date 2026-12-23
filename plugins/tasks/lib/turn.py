#!/usr/bin/env python3
"""A task's turns, inside the transient unit runs.py starts (or under setsid): `turn.py SID`. Runs Claude Code for
the spec's prompt (on its stdin, stream-json), appends its stream-json events to SID.jsonl between Nightdrive's own
start and end lines, and gives Claude at once what is written while it works (SID.queue, taken within POLL), which it reads in at its
next step, as a terminal does (#4308); what it couldn't take (written as a turn ended) is the next turn, until nothing
waits. A turn
ends at Claude's result, not when the process does: a command it left in the background keeps the process, which
turn.py then holds (SID.hold) and gives the next message to at once (#4009). A stop (systemctl stop, or SIGTERM)
ends Claude, and with it what it runs in the background, and says so in the events.

Kept to the standard library and away from Tasks' store: a unit starts with the user manager's environment, so the
caller's (its tasks folder, a test's) comes in the spec, for Claude and the tools it runs.
"""

import fcntl
import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import only_tools
import message_pictures
import permit_check
import plan_mode
import private
import system_prompt
from message_queue import requeue, take
from sent import Sent, recover

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
USER_UMASK = os.umask(0o022)
os.umask(USER_UMASK)          # read back: there is no other way to read it
# SID.jsonl is cut to its last turn past this, as a turn begins: the size of a run's files bounded, and a small one
# not written again each turn (#4707). KEEP_ENV in the spec's env sets another (a test's)
KEEP_BYTES = 512 * 1024
KEEP_ENV = "NIGHTDRIVE_TASKS_KEEP_EVENTS"
TURN_LINE = b'{"type": "nightdrive_turn"'     # a turn's first line (append's json.dumps), as pending.TURN
PERMIT = Path(__file__).resolve().parent / "permit.py"
REMOTE_TOOLS = Path(__file__).resolve().parent / "remote_tools.py"
BEGAN = Path(__file__).resolve().parent / "began.py"
SANDBOX_END = Path(__file__).resolve().parent / "sandbox_end.py"
TAKEN_ENV = "NIGHTDRIVE_TAKEN"   # a run on another computer: take_queue writes down what it took (remote_agent.py)
# Messages wait in the queue for the turn's end, as before #4308 (tests of the queue itself)
QUEUE_ONLY = "NIGHTDRIVE_TASKS_QUEUE_ONLY"     # in the spec's env (runs.PASS): turn.py runs with the unit's
ERR_CHARS = 300          # of Claude's stderr in a failed turn's message
# An Ask turn (ask.py, #3918): Claude Code's default mode, in which what isn't allowed here is asked on the task's
# page. It reads freely; a file it would write is refused, and a change to the tasks (done, split, a note) is a
# command the user allows or denies. Claude Code lets its own read-only commands (ls, grep, git status …) through
ASK_READS = ("Read", "Grep", "Glob", "LS", "Bash(git log:*)", "Bash(git show:*)", "Bash(git diff:*)",
             "Bash(git grep:*)", "Bash(git branch:*)", "Bash(rg:*)", "Bash(grep:*)", "Bash(tasks show:*)",
             "Bash(tasks list:*)", "Bash(tasks search:*)", "Bash(tasks thread:*)", "mcp__nightdrive__tasks_get",
             "mcp__nightdrive__tasks_list", "mcp__nightdrive__docs_search", "mcp__nightdrive__docs_read",
             # The answer to a session that asked (ask.py's line before the question says how)
             "mcp__nightdrive__tasks_message", "mcp__nightdrive__tasks_pm_message")
ASK_WRITES = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# Left out of a turn that doesn't ask for them (#3962): the skills and slash commands (their list is in the context
# on every turn) and the tools only they or an explicit request use. Measured with claude -p, 38.7k → 24.4k tokens a
# call. A prompt that names a slash command (/code-review) or a workflow turns them on for the rest of the session
# (SID.extras), so a run told once to use a skill keeps it in the turns after. A project manager's only for that turn:
# it lives long, and a slash command or a path like /usr in one message would cost it on every turn after
EXTRAS = ("Workflow", "ScheduleWakeup", "ReportFindings")
WANTS_EXTRAS = re.compile(r"(?:^|[\s(`'\"])/[a-z][a-z0-9:_-]*(?![\w/~-]|\.\w)|\b(?:ultracode|workflow)\b", re.I)
ASK_MS = 3600 * 1000     # how long Claude Code waits for permit.py's answer (MCP_TOOL_TIMEOUT): permit.WAIT
POLL = 0.3               # s: how often a held process's queue is looked at
# s: after its last background command ends, how long Claude may take to start its own turn about it before the
# process is let go (it starts one at once: the notification is its prompt)
SAID_GRACE = 30


def now_ms():
    return int(time.time() * 1000)


def append(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def take_queue(path):
    """What waits, as one prompt (several messages, a blank line between), and the file emptied; "" when none.
    On another computer (remote_agent.py, NIGHTDRIVE_TAKEN set) the queue is a copy of the one in Tasks, written by
    the mirror: taken under its lock, and what was taken written down (SID.taken), so Tasks drops the same messages"""
    if not os.environ.get(TAKEN_ENV):
        return "\n\n".join(take(path))
    with open(path.parent / (path.name + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        texts = take(path)
        if texts:
            with open(path.with_suffix(".taken"), "a", encoding="utf-8") as log:
                log.write("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts))
    return "\n\n".join(texts)


# An app's conversation held to its folder (chat.py --sandbox, #4901): its commands run in Claude Code's sandbox, with
# no network and no socket (so no D-Bus, no keyring, no desktop) and writes only in its folder; none may leave it
# (allowUnsandboxedCommands), and it doesn't start where there is none. A rule goes by how a command is spelled, the
# sandbox by what it does
SANDBOX = {"sandbox": {"enabled": True, "failIfUnavailable": True, "autoAllowBashIfSandboxed": True,
                       "allowUnsandboxedCommands": False, "network": {"allowedDomains": []}}}
# Claude Code's own tools that reach other sessions, which run outside the sandbox and as they are told: denied it.
# Its MCP servers are Tasks' alone (chat.py gives mcp {}), as the user's run outside it too
SANDBOX_DENIED = ("SendMessage", "ListAgents", "SendToProject", "SendToProjectContext", "RemoteTrigger", "CronCreate")


def sandbox_args(spec):
    """--settings with SANDBOX, and only the user's own settings: a project's in its folder, which the session may
    write, could have hooks, and they run outside the sandbox"""
    return ["--settings", json.dumps(SANDBOX), "--setting-sources", "user"] if spec.get("sandbox") else []


def wants_extras(prompt):
    return bool(WANTS_EXTRAS.search(prompt or ""))


def argv(spec, resume, extras=False):
    """Claude Code's command line; the turns' prompts come on its stdin (Claude.send)"""
    # --replay-user-messages: Claude Code says when it has read a message in (isReplay), so turn.py knows which of
    # those given mid-turn it took (Sent) and which are left for a turn of their own
    a = [spec["claude"], "-p", "--output-format", "stream-json", "--verbose", "--input-format", "stream-json",
         "--replay-user-messages"]
    a += ["--resume", spec["sid"]] if resume else ["--session-id", spec["sid"], "-n", spec["name"]]
    # Given on every turn: a resumed conversation takes Claude Code's defaults otherwise (#3868)
    for flag in ("model", "effort"):
        if spec.get(flag):
            a += [f"--{flag}", spec[flag]]
    # Claude Code gives an MCP server only the variables named here (and a few of its own): the taken log's too
    penv = {"NIGHTDRIVE_RUNS": str(RUNS), **({TAKEN_ENV: "1"} if os.environ.get(TAKEN_ENV) else {})}
    # timeout: Claude Code gives up on a call that sends nothing for 30 min (its idle limit), and the card outlived it
    # with Allow spinning (#4243). A server's own timeout lifts its idle limit too: a minute past permit.WAIT, so its
    # "Nobody answered" comes before Claude Code gives up
    tasks = {"command": sys.executable, "args": [str(PERMIT), spec["sid"]], "env": penv, "timeout": ASK_MS + 60_000}
    # One that doesn't start would fail every tool call as the prompt tool (#5612): left out then, and Claude told
    fault = permit_check.fault(tasks)
    # A project manager's rules (pm.py), an app's (chat.py): this turn's, not the conversation's first (#5078)
    a += system_prompt.args(with_note(spec, fault), child_env(spec))
    # Auto as the user's terminal sessions, or plan for Create plan (Claude looks and asks before it changes
    # anything). What auto would still ask goes to permit.py: Allow and Deny on the task's page
    denied = [] if extras else list(EXTRAS)
    if spec["mode"] == "ask":
        a += ["--permission-mode", "default", "--allowedTools", *ASK_READS]
        denied += ASK_WRITES
    else:
        a += ["--permission-mode", permission_mode(spec)]
        # Its own work, which the sandbox would still ask (chat.py --allow, #5529): held to its folder by the sandbox
        if spec.get("sandbox") and spec.get("allow"):
            a += ["--allowedTools", *spec["allow"]]
    denied += spec.get("deny") or []        # an app's conversation's own (chat.py --deny, #4789)
    if spec.get("sandbox"):
        denied += SANDBOX_DENIED
    a += sandbox_args(spec)
    only = spec.get("only")                 # nothing but these of Nightdrive's tools (chat.py --only-tools, #5070)
    if only:
        a += only_tools.args(only, config_dirs(spec)[0] if not spec.get("model") else "")
    if denied:
        a += ["--disallowedTools", *denied]
    if not extras or only:
        a += ["--disable-slash-commands"]
    permit = {"mcpServers": {} if fault else {"tasks": tasks}}
    # On another computer, Nightdrive's tools as calls the mirror makes on Tasks' computer (remote_tools.py, #4204)
    if spec.get("remote_tools"):
        permit["mcpServers"]["nightdrive"] = {"command": sys.executable, "args": [str(REMOTE_TOOLS), spec["sid"]],
                                              "env": {"NIGHTDRIVE_RUNS": str(RUNS)}}
    # The project's MCP servers, when it picked them (mcp_servers.py, #3966): only those, and Tasks' own
    if spec.get("mcp") is not None:
        permit["mcpServers"] = {**spec["mcp"], **permit["mcpServers"]}
        a += ["--strict-mcp-config"]
    # A file of its own, 0600, not the JSON itself: a server's env and headers hold its tokens, and a command line is
    # anyone's to read in ps for the whole turn (#4707). Gone as turn.py ends (main)
    a += ["--mcp-config", str(private.write(mcp_file(spec["sid"]), json.dumps(permit, ensure_ascii=False)))]
    if not fault:
        a += ["--permission-prompts", "host", "--permission-prompt-tool", "mcp__tasks__ask"]
    return a


def with_note(spec, fault):
    """The spec with permit_check's note after its rules, when the permission server doesn't start"""
    if not fault:
        return spec
    note = permit_check.NOTE.format(why=fault)
    return dict(spec, system=f"{spec['system']}\n\n{note}" if spec.get("system") else note)


def mcp_file(sid):
    return RUNS / f"{sid}.mcp.json"


def child_env(spec):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}   # not a child of another session
    for k, v in (spec.get("env") or {}).items():
        if v is None:
            env.pop(k, None)    # taken away (connectors.env: the claude.ai connectors as Claude Code's default)
        else:
            env[k] = v
    # Who it is when it writes to another session (handoff.caller): its task, or the project it manages (pm.py)
    if spec.get("number"):
        env["NIGHTDRIVE_TASK"] = str(spec["number"])
    if spec.get("project"):
        env["NIGHTDRIVE_PM"] = spec["project"]
    env["MCP_TOOL_TIMEOUT"] = str(ASK_MS)      # a question waits for the user, not Claude Code's usual minute
    return env


class Claude:
    """One claude -p process, given its turns as stream-json messages on stdin (#4009). A process, not one per turn,
    because a turn may leave a command running in the background (run_in_background: a local server): the process
    waits for it after its turn's result, and only it can take the next message while it does"""

    def __init__(self, argv, cwd, env, with_pictures=False):
        self.pictures = with_pictures         # the pictures a message names go with it (message_pictures.py, #5528)
        self.err = tempfile.TemporaryFile("w+", encoding="utf-8")
        # The user's umask, not turn.py's private one: what Claude makes in their project is as they'd make it
        self.p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.err, text=True, encoding="utf-8", umask=USER_UMASK)
        self.lines = queue.Queue()        # Claude's stdout, line by line, None at its end
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def _write(self, obj):
        try:
            self.p.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError):     # it has ended: its end is read from stdout
            pass

    def send(self, prompt):
        content = message_pictures.content(prompt) if self.pictures else prompt
        self._write({"type": "user", "message": {"role": "user", "content": content}})

    def control(self, request):
        """A change to the running process (its permission mode, its model); its answer is only logged"""
        self._write({"type": "control_request", "request_id": f"nightdrive-{now_ms()}", "request": request})

    def close(self):
        """No more turns: Claude ends once its own are over"""
        try:
            self.p.stdin.close()
        except OSError:
            pass

    def error(self):
        self.err.seek(0)
        err = self.err.read().strip()
        return err.splitlines()[-1][:ERR_CHARS] if err else f"Claude stopped ({self.p.wait()})"


def permission_mode(spec):
    """One held to its folder (sandbox) edits there by itself, and an edit anywhere else is asked on the app's pane:
    auto mode would let one through that a later command, outside the sandbox, runs (#4901)"""
    if spec["mode"] in ("ask", "plan"):
        return "default" if spec["mode"] == "ask" else "plan"
    if spec.get("only"):
        return "default"        # what isn't one of its tools is asked: auto would judge by itself
    return "acceptEdits" if spec.get("sandbox") else plan_mode.do_mode(spec)


def result_end(e):
    """A turn's end (status, message) from Claude's result event"""
    if not e.get("is_error"):
        return "done", ""
    said = e.get("result") or "; ".join(map(str, e.get("errors") or [])) or e.get("subtype") or "error"
    return "error", str(said).strip().splitlines()[-1][:ERR_CHARS] if str(said).strip() else "error"


def main(sid):
    global USER_UMASK
    USER_UMASK = private.umask()        # the run's files are its user's alone (#4707)
    private.folder(RUNS)
    spec_path, ev, pid_path, queue_path, extras_path, hold_path, sent_path, live_path = (
        RUNS / f"{sid}{s}" for s in (".json", ".jsonl", ".pid", ".queue", ".extras", ".hold", ".sent", ".live"))
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    sent = Sent(sent_path)
    claude = None
    as_begun = {}       # the spec's mode as Claude was started (handed() changes spec["mode"] after)
    stopped = False

    def on_term(signum, frame):
        nonlocal stopped
        stopped = True
        if claude and claude.p.poll() is None:
            claude.p.terminate()
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    def begin(prompt, by=""):
        """A turn starts: the pid file says it runs (its mtime, since when), the hold file goes"""
        store_write(pid_path, f"{os.getpid()}\n")       # whole at once: a reader never sees it empty (#4704)
        hold_path.unlink(missing_ok=True)
        line = {"type": "nightdrive_turn", "prompt": prompt, "mode": spec["mode"], "at": now_ms()}
        with events_lock(ev):   # prune.py's cut waits, and then finds the turn running
            # On another computer too (#4922): the cut file is a new one (renamed over), which serve tells the
            # mirror by its inode, and the mirror takes it again from the start
            keep_last_turn(ev, keep_bytes(spec.get("env")))
            append(ev, dict(line, by=by) if by else line)
        sent.clear()        # given after the last turn's last step: this turn's prompt now, not a line that waits
        if prompt:
            turn_began(spec)

    def end(status, message):
        append(ev, {"type": "nightdrive_end", "status": status, "message": message, "at": now_ms()})

    def hold(tasks):
        """Between turns, Claude kept for its background commands: not running, so what is written comes as a new
        turn (runs.launch hands it over in the queue), and the page can say what still runs"""
        store_write(hold_path, json.dumps({"pid": os.getpid(), "tasks": tasks, "started": started_as(spec, as_begun)},
                                          ensure_ascii=False) + "\n")
        pid_path.unlink(missing_ok=True)

    # Resumed when Claude Code has the conversation already (a turn ran, here or in a terminal)
    resume = any(any(Path(d).glob(f"projects/*/{sid}.jsonl")) for d in config_dirs(spec))
    prompt = spec["prompt"]
    recover(sent_path, queue_path, give_back)       # from a turn.py that was killed (#4703)
    try:
        while prompt and not stopped:
            spec["mode"] = current(spec_path, "mode", spec["mode"])     # do once a plan is approved (plan_mode.py)
            # Written with a message the held process took, which had its own: this new one can have them (#5078)
            spec["system"] = current(spec_path, "system", spec.get("system"))
            begin(prompt)
            extras = wants_extras(prompt)
            if extras and not spec.get("project") and not extras_path.exists():
                extras_path.write_text("1\n")
            as_begun = {"mode": spec["mode"]}
            try:
                claude = Claude(argv(spec, resume, extras or extras_path.exists()), spec["dir"], child_env(spec),
                                message_pictures.wanted(spec))
            except OSError as e:
                # Its folder gone, Claude Code not there: the turn ends as failed, so the page shows its prompt red
                # with Retry (pending.py) instead of losing it without a word (#4013's message, #4015)
                end("error", f"Claude couldn't start in {spec['dir']}: {e.strerror or e}"[:ERR_CHARS])
                prompt = ""
                break
            if stopped:                                              # a stop as it started
                claude.p.terminate()
            claude.send(prompt)
            resume = True
            prompt = feed(claude, spec, spec_path, queue_path, ev, begin, end, hold, lambda: stopped,
                          sent, live_path)
            if not prompt and not stopped:
                # A message written as the last turn ended (after feed's last look, while the pid file still said
                # a turn runs) went to the queue: taken now, or it would wait there with nothing to take it
                pid_path.unlink(missing_ok=True)
                prompt = take_queue(queue_path)
        if prompt and prompt is not spec["prompt"]:
            give_back(queue_path, [prompt])         # a Stop after it was taken and before its turn began
    finally:
        pid_path.unlink(missing_ok=True)
        hold_path.unlink(missing_ok=True)
        live_path.unlink(missing_ok=True)
        mcp_file(sid).unlink(missing_ok=True)   # Claude read it as it started, and has ended
    close_sandbox(spec)


def feed(claude, spec, spec_path, queue_path, ev, begin, end, hold, stopped, sent, live_path):
    """Claude's events into SID.jsonl until the process ends; returns what waits for a new process ("" for none).
    While a turn runs, what is written goes to Claude at once (#4308): it reads it in at its next step, in the same
    turn (sent). SID.live says it does, so runs.say can tell the writer "sent" and not "queued". A turn ends at its
    result. A message then waiting goes to the same process when it still has commands in the background, else to a
    new one (its mode, extras and model as the next turn wants them). With background commands and nothing waiting
    the process is held: a message written meanwhile is its next turn at once, and a command that ends makes Claude
    start a turn of its own, to say so"""
    busy = True
    background = []        # Claude's background tasks (background_tasks_changed): [{task_id, description, …}]
    idle_since = 0         # when the last background task ended, nothing running: Claude's own turn should follow
    closing = False
    # Given mid-turn, not read in by its result: Claude's next turn in this process is theirs. They stay in SID.sent
    # until it begins: a Stop, or a Claude that ended first, lost them when only this had them (#4703)
    owed = []
    # On another computer too (#4308: #4304's run there couldn't be told to stop): take_queue writes down what it took,
    # and the mirror shows SID.sent and SID.live in Tasks (remote_agent.state)
    mid = not (spec.get("env") or {}).get(QUEUE_ONLY)
    owed_since = 0.0
    looked = 0.0

    def live(on):
        if on and not live_path.exists():
            live_path.write_text(f"{os.getpid()}\n")
        elif not on:
            live_path.unlink(missing_ok=True)

    while True:
        accepting = mid and busy and not closing and not stopped()
        live(accepting)
        if accepting and time.monotonic() - looked >= POLL:
            looked = time.monotonic()
            nxt = take_queue(queue_path)
            if nxt:
                sent.add(nxt)
                claude.send(nxt)
        try:
            line = claude.lines.get(timeout=POLL)
        except queue.Empty:
            line = ""
        if line is None:                                         # Claude has ended
            live(False)
            if busy:
                end(*(("cancelled", "Stopped") if stopped() else ("error", claude.error())))
            # What it was given and never read in waits again, first; then what waits (written during the turn, or
            # as it ended) is the new process's first turn
            give_back(queue_path, sent.unread())
            sent.clear()
            return "" if stopped() else take_queue(queue_path)
        if line:
            try:
                e = json.loads(line)
            except ValueError:
                e = {}
            e = e if isinstance(e, dict) else {}
            if not busy and (e.get("type") != "system" or e.get("subtype") == "init"):
                busy = True
                if owed:                                         # its turn for what came after its last step
                    begin("\n\n".join(owed))
                    owed = []
                else:                                            # Claude's own turn: a background command ended
                    begin("", by="background")
            with open(ev, "a", encoding="utf-8") as out:
                out.write(line if line.endswith("\n") else line + "\n")
            sent.seen(e)
            if e.get("type") == "system" and e.get("subtype") == "background_tasks_changed":
                background = [t for t in e.get("tasks") or [] if isinstance(t, dict)]
                idle_since = 0 if background else time.monotonic()
                if not busy and background:
                    hold(background)
            if e.get("type") != "result" or not busy or stopped():
                continue
            busy = False
            live(False)
            end(*result_end(e))
            # Given after its last step: Claude Code takes it as a turn of its own right away, in this process. It is
            # that turn's prompt once it begins (above), as a queued one would be
            owed = sent.unread()
            if owed:
                owed_since = time.monotonic()
                continue
            if closing:
                continue
            if not background:
                # What waits stays in the queue until the new process's turn begins with it (taken as Claude
                # ends, below): taken now, it was in neither the queue nor a turn while this one closed, and the
                # thread showed it gone and then back (#4132)
                closing = True
                claude.close()
                continue
            nxt = take_queue(queue_path)
            if nxt:
                busy = True
                handed(claude, spec, spec_path)
                begin(nxt)
                claude.send(nxt)
            else:
                hold(background)
            continue
        # Nothing from Claude for a while: between turns, a message may have come
        if owed and not busy and time.monotonic() - owed_since > SAID_GRACE:
            # Its turn never came: they wait for the next process instead of being lost with this one
            give_back(queue_path, owed)
            sent.clear()
            owed = []
            closing = True
            claude.close()
            continue
        if busy or closing or stopped() or owed:
            continue
        nxt = take_queue(queue_path)
        if nxt:
            busy = True
            handed(claude, spec, spec_path)
            begin(nxt)
            claude.send(nxt)
        elif not background and idle_since and time.monotonic() - idle_since > SAID_GRACE:
            closing = True                                       # its commands ended without a turn of its own
            claude.close()


def give_back(queue_path, texts):
    """What Claude never read in, waiting again first. On another computer the queue is the mirror's copy of Tasks',
    which it would write over: SID.returned instead, which the mirror puts back at the head of Tasks' queue"""
    if not texts:
        return
    if not os.environ.get(TAKEN_ENV):
        return requeue(queue_path, texts)
    with open(queue_path.parent / (queue_path.name + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(queue_path.with_suffix(".returned"), "a", encoding="utf-8") as log:
            log.write("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts))


def turn_began(spec):
    """A turn with a prompt is more work: its task neither ready nor done any more (began.py, #4235), the queue's turn
    too, which nothing in Tasks starts. Not an Ask turn (it only reads), not a project manager's (no task), not on
    another computer (its store isn't the task's: Tasks did it as the message was written)"""
    if not spec.get("number") or spec.get("mode") == "ask" or os.environ.get(TAKEN_ENV):
        return
    try:
        subprocess.run([sys.executable, str(BEGAN), str(spec["number"])], env=child_env(spec), timeout=20,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass    # the turn goes on: the task's Ready is a mark, not the work


def close_sandbox(spec):
    """The worktree's sandbox down now that the task's Claude has ended (sandbox_end.py, #5849). After the pid file has
    gone: the task shows as ended meanwhile, and a new turn waits for it (one_run's lock). Not for a session with no
    task, nor on another computer, where Tasks makes no worktree"""
    if not spec.get("number") or os.environ.get(TAKEN_ENV):
        return
    try:
        subprocess.run([sys.executable, str(SANDBOX_END), str(spec["number"])], env=child_env(spec), timeout=60,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass    # it goes with Land or the worktree


def started_as(spec, begun=None):
    """What Claude took from its command line and environment as it started, which a running one can't be told (its
    mode and model it can: handed): a message for a held process wanting other values needs a new one (runs._launch,
    #4708). Its account (CLAUDE_CONFIG_DIR), effort, Ask's read-only tools or not, the rules it may not run, those it runs unasked and its sandbox.
    begun: the spec's values as Claude was started, where they have changed since"""
    s = {**spec, **(begun or {})}
    return {"config": (s.get("env") or {}).get("CLAUDE_CONFIG_DIR") or "", "effort": s.get("effort") or "",
            "ask": s.get("mode") == "ask", "deny": sorted(s.get("deny") or []),
            # Only when it is: a hold written before there was a sandbox is as it wants still, not let go (runs.let_go_for)
            **({"sandbox": True} if s.get("sandbox") else {}),
            **({"allow": sorted(s["allow"])} if s.get("allow") else {}),
            **({"only": sorted(s["only"])} if s.get("only") else {})}


def handed(claude, spec, spec_path):
    """A message for the held process: the mode and model the caller wrote in the spec, as Claude takes them while it
    runs (the rest of its flags stay as it was started)"""
    try:
        now = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    was = permission_mode(spec)
    spec["mode"] = now.get("mode") or spec["mode"]
    if permission_mode(spec) != was:
        claude.control({"subtype": "set_permission_mode", "mode": permission_mode(spec)})
    if now.get("model") and now.get("model") != spec.get("model"):
        spec["model"] = now["model"]
        claude.control({"subtype": "set_model", "model": now["model"]})


def events_lock(ev):
    """SID.jsonl's cut and a new turn's first line one at a time (prune.py cuts an idle session's)"""
    import contextlib

    @contextlib.contextmanager
    def held():
        with open(ev.parent / (ev.name + ".lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield
    return held()


def keep_bytes(env):
    try:
        return int((env or {}).get(KEEP_ENV) or KEEP_BYTES)
    except ValueError:
        return KEEP_BYTES


def keep_last_turn(ev, over=0):
    """SID.jsonl cut to its last turn once it is over `over` bytes, before a new one begins: the file held every
    turn's stream (2.5 GB in one user's runs), and what reads it wants only the last (runs.outcome,
    pending.last_turn); the conversation itself is Claude Code's transcript (#4707). Written whole and renamed, so a
    reader sees one file or the other"""
    try:
        if ev.stat().st_size <= over:
            return
        raw = ev.read_bytes()
    except OSError:
        return
    at = raw.rfind(TURN_LINE)
    if at <= 0:
        return
    store_write(ev, raw[at:].decode("utf-8", "replace"))


def store_write(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def current(spec_path, key, was):
    """The spec's value as the file has it now"""
    try:
        return json.loads(spec_path.read_text(encoding="utf-8")).get(key) or was
    except (OSError, ValueError):
        return was


def config_dirs(spec):
    """Claude Code's folder for this session's account (work.config_dirs has them all)"""
    conf = (spec.get("env") or {}).get("CLAUDE_CONFIG_DIR")
    return [conf] if conf else [str(Path.home() / ".claude")]


if __name__ == "__main__":
    main(sys.argv[1])
