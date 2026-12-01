#!/usr/bin/env python3
"""The Claude session outside Tasks that works on a task (#3994): a terminal's session (`claude` in a terminal, a
`terminal-or-claude --task` one) has no X-NIGHTDRIVE-SESSION of its own, so the task's page said "No session yet" while
that session worked on it and waited for the user's yes. When such a session adds the task, sets why it waits, writes
its note or marks it done (tasks_add, tasks_edit, tasks_done), the task keeps its session id and name here, and the
page's Claude pane shows it with its state (claude-sessions' row of that id) and a button to its terminal.

A line added to the note alone (--note-append) is kept only when it names the task itself, "#N" (its_work, #4002): a
commit's "(#N)" is the session's work on it, while a release line on the release's task (#3706) or a side note on
another task names the task it came from, and would make any session that added one "the release's session".

Not kept:
- the task's own session (the one Tasks started), which the page shows anyway;
- a session of another task (NIGHTDRIVE_TASK names another one): a run that also asks about this task's commit is
  waiting-by's (track.py, #3904), and one adding a line to the release's task isn't working on it;
- the user's own changes (signal_emit.by: the window's, a command typed in a terminal);
- a project manager's (NIGHTDRIVE_PM, or a name ending "PM" / "Project Manager", as claude-sessions' pm), which
  touches every task it keeps track of.
The caller is found up the process tree: the nightdrive MCP server runs under Claude Code, the command under the
server, and Claude Code writes <its config dir>/sessions/PID.json with the session's id and name.
"""

import json
import os
import re
from pathlib import Path

import signal_emit

ID = "X-NIGHTDRIVE-OUTSIDE-SESSION"
NAME = "X-NIGHTDRIVE-OUTSIDE-NAME"
DEPTH = 12              # processes looked up for the caller's Claude Code
NAME_MAX = 120          # a session's name as kept: a chip, not a note
PM_NAME = re.compile(r"\s+(project\s+manager|pm)\s*$", re.I)    # claude-sessions' PM_NAME


def parent_of(pid):
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return int(stat[stat.rindex(")") + 2:].split()[1])   # after the name, which may hold spaces: state, ppid
    except (OSError, ValueError, IndexError):
        return 0


def config_dirs():
    """Claude Code's accounts' folders, the caller's own first (work.config_dirs, without importing work)"""
    home = Path.home()
    own = [os.environ["CLAUDE_CONFIG_DIR"]] if os.environ.get("CLAUDE_CONFIG_DIR") else []
    return own + [str(home / ".claude")] + sorted(str(p) for p in home.glob(".claude-*"))


def caller():
    """{id, name} of the Claude Code session this runs under (its sessions/PID.json), {} when none is found"""
    confs = config_dirs()
    pid = os.getppid()
    for _ in range(DEPTH):
        if pid <= 1:
            break
        for conf in confs:
            try:
                rec = json.loads((Path(conf) / "sessions" / f"{pid}.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            return {"id": rec.get("sessionId") or "", "name": rec.get("name") or ""}
        pid = parent_of(pid)
    return {}


def its_work(line, number):
    """True when a line added to the task's note names the task itself (#N, not #N0): its commit, its own work"""
    if not line or not number:
        return False
    return re.search(rf"#{number}(?!\d)", line) is not None


def note(task, number, who=None, own=""):
    """Keeps who (caller() unless given) on the task when it is a session outside Tasks working on it; own: the task's
    own session id. True when it was kept."""
    # Only Claude's: the window's own changes are the user's (Cli.qml says so, even when it was started from a Claude
    # session's shell), and so are a command typed in a terminal
    if signal_emit.by() != "claude":
        return False
    who = caller() if who is None else who
    sid = (who or {}).get("id") or ""
    name = " ".join(((who or {}).get("name") or "").split())[:NAME_MAX]
    if not sid or sid == own:
        return False
    if os.environ.get("NIGHTDRIVE_PM") or PM_NAME.search(name):
        return False
    of = os.environ.get("NIGHTDRIVE_TASK", "").strip().lstrip("#")
    if of.isdigit() and int(of) != number:
        return False
    task.set(ID, sid)
    if name:
        task.set(NAME, name)
    else:
        task.remove(NAME)
    return True


def of(task):
    """{id, name} of the session outside Tasks kept on the task, None when there is none"""
    sid = task.get(ID).strip()
    return {"id": sid, "name": task.get(NAME).strip()} if sid else None
