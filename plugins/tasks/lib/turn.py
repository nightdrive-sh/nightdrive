#!/usr/bin/env python3
"""A task's turns, inside the transient unit runs.py starts (or under setsid): `turn.py SID`. Runs Claude Code for
the spec's prompt, appends its stream-json events to SID.jsonl between Nightdrive's own start and end lines, then takes
what was written meanwhile (SID.queue) as the next turn, until nothing waits. A stop (systemctl stop, or SIGTERM)
ends Claude and says so in the events.

Kept to the standard library and away from Tasks' store: a unit starts with the user manager's environment, so the
caller's (its tasks folder, a test's) comes in the spec, for Claude and the tools it runs.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import plan_mode

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
PERMIT = Path(__file__).resolve().parent / "permit.py"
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


def now_ms():
    return int(time.time() * 1000)


def append(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def take_queue(path):
    """What waits, as one prompt (several messages, a blank line between), and the file emptied; "" when none"""
    taking = path.with_suffix(".taking")
    try:
        os.replace(path, taking)       # atomic: a message written now goes into a new queue file
    except OSError:
        return ""
    try:
        texts = [json.loads(l) for l in taking.read_text(encoding="utf-8").splitlines() if l.strip()]
    finally:
        taking.unlink(missing_ok=True)
    return "\n\n".join(t for t in texts if isinstance(t, str) and t.strip())


def wants_extras(prompt):
    return bool(WANTS_EXTRAS.search(prompt or ""))


def argv(spec, prompt, resume, extras=False):
    a = [spec["claude"], "-p", "--output-format", "stream-json", "--verbose"]
    a += ["--resume", spec["sid"]] if resume else ["--session-id", spec["sid"], "-n", spec["name"]]
    # Given on every turn: a resumed conversation takes Claude Code's defaults otherwise (#3868)
    for flag in ("model", "effort"):
        if spec.get(flag):
            a += [f"--{flag}", spec[flag]]
    # A project manager's rules (pm.py), on every turn: a resumed conversation doesn't keep a system prompt
    if spec.get("system"):
        a += ["--append-system-prompt", spec["system"]]
    # Auto as the user's terminal sessions, or plan for Create plan (Claude looks and asks before it changes
    # anything). What auto would still ask goes to permit.py: Allow and Deny on the task's page
    mode = plan_mode.do_mode(spec)
    denied = [] if extras else list(EXTRAS)
    if spec["mode"] == "ask":
        a += ["--permission-mode", "default", "--allowedTools", *ASK_READS]
        denied += ASK_WRITES
    else:
        a += ["--permission-mode", "plan" if spec["mode"] == "plan" else mode]
    if denied:
        a += ["--disallowedTools", *denied]
    if not extras:
        a += ["--disable-slash-commands"]
    permit = {"mcpServers": {"tasks": {"command": sys.executable, "args": [str(PERMIT), spec["sid"]],
                                          "env": {"NIGHTDRIVE_RUNS": str(RUNS)}}}}
    # The project's MCP servers, when it picked them (mcp_servers.py, #3966): only those, and Tasks' own
    if spec.get("mcp") is not None:
        permit["mcpServers"] = {**spec["mcp"], **permit["mcpServers"]}
        a += ["--strict-mcp-config"]
    a += ["--mcp-config", json.dumps(permit), "--permission-prompts", "host",
          "--permission-prompt-tool", "mcp__tasks__ask"]
    return a + ["--", prompt]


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


def main(sid):
    spec_path, ev, pid_path, queue, extras_path = (
        RUNS / f"{sid}{s}" for s in (".json", ".jsonl", ".pid", ".queue", ".extras"))
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    pid_path.write_text(f"{os.getpid()}\n")
    child = None
    stopped = False

    def on_term(signum, frame):
        nonlocal stopped
        stopped = True
        if child and child.poll() is None:
            child.terminate()
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    # Resumed when Claude Code has the conversation already (a turn ran, here or in a terminal)
    resume = any(any(Path(d).glob(f"projects/*/{sid}.jsonl")) for d in config_dirs(spec))
    prompt = spec["prompt"]
    try:
        while prompt and not stopped:
            spec["mode"] = current_mode(spec_path, spec["mode"])     # do once a plan is approved (plan_mode.py)
            append(ev, {"type": "nightdrive_turn", "prompt": prompt, "mode": spec["mode"], "at": now_ms()})
            extras = wants_extras(prompt)
            if extras and not spec.get("project") and not extras_path.exists():
                extras_path.write_text("1\n")
            with open(ev, "a", encoding="utf-8") as out:
                child = subprocess.Popen(argv(spec, prompt, resume, extras or extras_path.exists()), cwd=spec["dir"], env=child_env(spec),
                                         stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, text=True)
                _, err = child.communicate()
            resume = True
            if stopped:
                status, message = "cancelled", "Stopped"
            elif child.returncode:
                status = "error"
                message = (err or "").strip().splitlines()[-1][:ERR_CHARS] if (err or "").strip() else f"Claude stopped ({child.returncode})"
            else:
                status, message = "done", ""
            append(ev, {"type": "nightdrive_end", "status": status, "message": message, "at": now_ms()})
            prompt = "" if stopped else take_queue(queue)
    finally:
        pid_path.unlink(missing_ok=True)


def current_mode(spec_path, was):
    try:
        return json.loads(spec_path.read_text(encoding="utf-8")).get("mode") or was
    except (OSError, ValueError):
        return was


def config_dirs(spec):
    """Claude Code's folder for this session's account (work.config_dirs has them all)"""
    conf = (spec.get("env") or {}).get("CLAUDE_CONFIG_DIR")
    return [conf] if conf else [str(Path.home() / ".claude")]


if __name__ == "__main__":
    main(sys.argv[1])
