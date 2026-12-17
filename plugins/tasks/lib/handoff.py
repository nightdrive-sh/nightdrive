#!/usr/bin/env python3
"""One Claude session handing work to another through Tasks (#3868): Claude's tasks_run and tasks_message.

- **tasks_run** starts work on a task as a run inside Tasks (runs.py), shown on the task's page and in the sessions
  bar, beside the session that opened it (its openerName). A task whose session has ended goes on with it. On
  Opus at medium unless given, as `nightdrive ask` (a session another one opens shouldn't take the user's default
  model); a session keeps its model, effort and folder after that (runs.remember). `terminal` opens the same session
  in a terminal instead, in the background: the task still knows its session.
- **tasks_message** writes to a task's session: given to the turn that runs (Claude reads it at its next step,
  #4308), typed into its terminal when
  one shows it (as `nightdrive schedule --to` types: a countdown first, never while it waits for an answer), else a
  turn of its own with it. A line before it says who wrote, so it isn't taken for the user's, and how to answer:
  the caller's task (NIGHTDRIVE_TASK, which a run and a `--task` session have), else its Claude Code session's name,
  found up the process tree (the nightdrive MCP server runs under Claude Code, the command under the server).
- **Access** asks once per project (the tools' asks_if: `tasks asks N` says `first LIST`): a session can't start
  work in a project the user hasn't let Claude start work in. A session on another computer asks once more for its
  own (`first LIST (asked from HOST)`, #4702): the user's Allow for a session here doesn't let that host's start
  Claude in this computer's folders with its own words, and the card says which computer asks.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import began
import numbering
import one_run
import outside
import runs
import store
import user_given
import work

MODEL = "opus"          # a session tasks_run starts, unless given: nightdrive ask's
EFFORT = "medium"
SCRIPTS = work.REPO / "config/hypr/scripts"
# The sessions open in a terminal (claude-sessions' rows); a test puts one here that prints its own
LIVE = Path(os.environ.get("NIGHTDRIVE_TASKS_LIVE") or work.REPO / "config/topbar/scripts/claude-sessions")
# A test's typing in place of the terminal's (`TYPE ADDRESS TEXT`): never the desktop's windows from a test
TYPE = os.environ.get("NIGHTDRIVE_TASKS_TYPE", "")


# Who calls

def session_name():
    """The name of the Claude Code session this runs under (outside.caller), "" when none is found"""
    return outside.caller().get("name") or ""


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
    if TYPE:
        subprocess.run([TYPE, row["address"], text], check=True, timeout=30, stdin=subprocess.DEVNULL)
        return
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
    # The check and the start under the task's lock (#4336): a Do task pressed at the same moment waits, then finds
    # this run alive
    with one_run.starting(task):
        _, _, task = store.find(ref)
        return _run(ref, task, n, message, plan, model, effort, given, terminal, acct, who)


def _run(ref, task, n, message, plan, model, effort, given, terminal, acct, who):
    sid = task.get(work.SESSION)
    if one_run.alive(sid):
        one_run.refuse(n, sid, "tasks_run")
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
    user_given.note(user_given.of_task(task), text)     # a mail or file the caller was given, handed on
    said = sender(who) + "\n\n" + text
    out = {"number": n, "session": sid, "title": task.get("SUMMARY")}
    if runs.running(sid):
        return dict(out, delivered=runs.say(sid, said))
    row = in_terminal(sid)
    if row:
        type_in(row, said)
        began.began(ref)    # its turn in a terminal: no turn.py to say so (#4235)
        return dict(out, delivered="typed")
    got = work.start(ref, work.last_mode(sid), said, opener=opener(who))
    return dict(out, delivered=got.get("delivered", "turn"))     # a turn another started meanwhile got it


def asked_from():
    """The host of the calling session when it runs on another computer, "" for one here: remote_calls gives its
    server the session's id, whose run here is mirrored (remote.folder_of); a local session's id has no such file"""
    import remote   # here: it imports runs and remote_calls, which a plain tasks command doesn't need
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    where = remote.parse(remote.folder_of(sid)) if sid and "/" not in sid else None
    return where[0] if where else ""


def access_key(project):
    """`first PROJECT`, the project's once-only Allow, of its own for each computer a session asks from (#4702)"""
    host = asked_from()
    return f"first {project}" + (f" (asked from {host})" if host else "")


def asks(ref):
    """Access's key for tasks_run and tasks_message (asks_if): the task's project, and the computer that asks"""
    import action_claude    # here: it imports this file
    lst, _, task = store.find(ref)
    if action_claude.asks_first(task.get("UID")):
        return "yes"        # a deploy to production, run once, isn't run again on the project's once-only Allow
    return access_key(lst["name"])
