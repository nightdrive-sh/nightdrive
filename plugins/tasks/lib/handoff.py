#!/usr/bin/env python3
"""One Claude session handing work to another through Tasks (#3868): Claude's tasks_run and tasks_message.

- **tasks_run** starts work on a task as a run inside Tasks (runs.py), shown on the task's page and in the sessions
  bar, beside the session that opened it (its openerName). A task whose session has ended goes on with it. On
  Opus at medium unless given, as `nightdrive ask` (a session another one opens shouldn't take the user's default
  model); a session keeps its model, effort and folder after that (runs.remember). `terminal` opens the same session
  in a terminal instead, in the background: the task still knows its session.
- **tasks_message** writes to a task's session: kept for the next turn while one runs, typed into its terminal when
  one shows it (as `nightdrive schedule --to` types: a countdown first, never while it waits for an answer), else a
  turn of its own with it. A line before it says who wrote, so it isn't taken for the user's, and how to answer:
  the caller's task (NIGHTDRIVE_TASK, which a run and a `--task` session have), else its Claude Code session's name,
  found up the process tree (the nightdrive MCP server runs under Claude Code, the command under the server).
- **Access** asks once per project (the tools' asks_if: `tasks asks N` says `first LIST`): a session can't start
  work in a project the user hasn't let Claude start work in.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import numbering
import runs
import store
import work

MODEL = "opus"          # a session tasks_run starts, unless given: nightdrive ask's
EFFORT = "medium"
DEPTH = 12              # processes looked up for the caller's Claude Code
SCRIPTS = work.REPO / "config/hypr/scripts"
# The sessions open in a terminal (claude-sessions' rows); a test puts one here that prints its own
LIVE = Path(os.environ.get("NIGHTDRIVE_TASKS_LIVE") or work.REPO / "config/topbar/scripts/claude-sessions")


# Who calls

def parent_of(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return int(stat[stat.rindex(")") + 2:].split()[1])   # after the name, which may hold spaces: state, ppid
    except (OSError, ValueError, IndexError):
        return 0


def session_name():
    """The name of the Claude Code session this runs under (its sessions/PID.json), "" when none is found"""
    confs = ([os.environ["CLAUDE_CONFIG_DIR"]] if os.environ.get("CLAUDE_CONFIG_DIR") else []) + work.config_dirs()
    pid = os.getppid()
    for _ in range(DEPTH):
        if pid <= 1:
            break
        for conf in confs:
            try:
                return json.loads((Path(conf) / "sessions" / f"{pid}.json").read_text(encoding="utf-8")).get("name") or ""
            except (OSError, ValueError):
                pass
        pid = parent_of(pid)
    return ""


def caller():
    """{task: M or 0, title, pm, project, name}: the calling session's task, or the project it is the project manager
    of (NIGHTDRIVE_PM, a list id: pm.py's runs), and its session's name, as far as known"""
    m = os.environ.get("NIGHTDRIVE_TASK", "")
    title = ""
    if m.isdigit():
        try:
            title = store.find(m)[2].get("SUMMARY")
        except ValueError:
            pass
    pm = os.environ.get("NIGHTDRIVE_PM", "")
    project = next((l["name"] for l in store.lists() if l["id"] == pm), "") if pm else ""
    return {"task": int(m) if m.isdigit() else 0, "title": title, "pm": pm if project else "", "project": project,
            "name": session_name()}


def opener(who):
    """The name the sessions bar groups a run beside: its opener's session, or the run of the caller's task or
    project manager"""
    if who["name"]:
        return who["name"]
    if who.get("pm"):
        return who["project"] + " PM"
    return f"#{who['task']} {who['title']}"[:work.NAME_CHARS] if who["task"] else ""


def sender(who):
    if who.get("pm"):
        return f"[From {who['project']}'s project manager: answer it with tasks_pm_message {who['project']}.]"
    if who["task"]:
        return f"[From the session of task #{who['task']} {who['title']}: answer it with tasks_message {who['task']}.]"
    if who["name"]:
        return f"[From the Claude session \"{who['name']}\": answer it with SendMessage to \"{who['name']}\".]"
    return "[From another Claude session.]"


def not_own(who, n):
    if who["task"] and who["task"] == n:
        raise ValueError(f"#{n} is this session's own task.")


# Its terminal

def in_terminal(sid):
    """claude-sessions' row of the session when a terminal shows it ({id, name, address, status}), else None"""
    try:
        p = subprocess.run([str(LIVE)], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        rows = json.loads(p.stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return next((r for r in rows if r.get("id") == sid and r.get("address")), None)


def type_in(row, text):
    """Typed into the terminal's session (schedule_claude's way: a countdown, then Companion's typing)"""
    if row.get("status") == "waiting":
        raise ValueError(f"{row.get('name') or row['id']} waits for the user's answer in its terminal: try later.")
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import schedule_claude
    code, said = schedule_claude.into_window(row, text)
    if code:
        raise ValueError(said)


# The tools

def run(ref, message=None, plan=False, model="", effort="", given="", terminal=False, acct=""):
    """tasks_run: a turn of the task's session (a new one, or the one it has, resumed), or it in a terminal.
    acct: the Claude account a new session runs on (account.py; one begun stays on its own)"""
    _, _, task = store.find(ref)
    n = numbering.number(task)
    who = caller()
    not_own(who, n)
    sid = task.get(work.SESSION)
    if sid and runs.running(sid):
        raise ValueError(f"#{n} has a turn running: tasks_message writes to it.")
    if sid and in_terminal(sid):
        raise ValueError(f"#{n}'s session is open in a terminal: tasks_message writes to it.")
    kept = runs.settings(sid) if sid else {}
    model = model or kept.get("model") or MODEL
    effort = effort or kept.get("effort") or EFFORT
    kind = "plan" if plan else "do"
    if terminal:
        out = work.terminal(ref, kind, message, model, effort, given, background=True, acct=acct)
    else:
        out = work.start(ref, kind, message, model, effort, given, opener(who), acct)
    return dict(out, terminal=terminal, title=task.get("SUMMARY"))


def message(ref, text):
    """tasks_message: to the task's session, with who wrote it"""
    _, _, task = store.find(ref)
    n = numbering.number(task)
    who = caller()
    not_own(who, n)
    sid = task.get(work.SESSION)
    if not sid:
        raise ValueError(f"#{n} has no session: tasks_run starts one.")
    said = sender(who) + "\n\n" + text
    out = {"number": n, "session": sid, "title": task.get("SUMMARY")}
    if runs.running(sid):
        runs.say(sid, said)
        return dict(out, delivered="queued")
    row = in_terminal(sid)
    if row:
        type_in(row, said)
        return dict(out, delivered="typed")
    work.start(ref, work.last_mode(sid), said, opener=opener(who))
    return dict(out, delivered="turn")


def asks(ref):
    """Access's key for tasks_run and tasks_message (asks_if): the task's project"""
    lst, _, _ = store.find(ref)
    return f"first {lst['name']}"
