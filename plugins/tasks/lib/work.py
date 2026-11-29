#!/usr/bin/env python3
"""A task Claude works on (TasksNew, tasksnew/PLAN.md): the task a task is in, its Claude Code session, the folder
of its project (list), and the session started, continued or written to from the window.

- **In a task:** RELATED-TO;RELTYPE=PARENT, the standard way, which other apps read too. One level for now.
- **Session:** X-NIGHTDRIVE-SESSION, a Claude Code session id. Tasks gives the id (`claude --session-id`), so the
  task knows its session before it has written anything, and the sessions bar's data (claude-sessions' sid) finds it.
- **Folder:** where a project's sessions run. A path is this computer's (another has its checkout elsewhere), so it
  isn't in the synced files but in ~/.config/nightdrive/tasks/folders.json, {list id: path}.
- **Start:** inside Tasks, without a terminal (runs.py, #3869): Do task, Create plan and what is written on the task's
  page are turns of its session, named "#N title". Create plan runs in plan mode: Claude asks before anything changes.
  A terminal is a separate action (terminal()), for what the window doesn't do.
- **Conversation:** read from the session's transcript by Companion's reader (config/companion/lib/transcript.py).
"""

import glob
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import numbering
import runs
import store
from ics import Line

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TERMINAL = REPO / "config/hypr/scripts/terminal-or-claude"
COMPANION = REPO / "config/companion/lib"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/tasks"
FOLDERS = CONFIG / "folders.json"
SESSION = "X-NIGHTDRIVE-SESSION"
NAME_CHARS = 48     # of the title in the session's name: the sessions bar shortens it anyway
NOTE_CHARS = 6000   # of the note in the first prompt: a longer one is read with `tasks show`

DO = """Do task #{n}: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}` gives it again, with the tasks inside it), kept there and
nowhere else: don't look for its number in another tracker or log it there. Commit the way this project does, with
(#{n}) at the end of the message. When it is done, end your reply with a line starting with ✅; I mark the task done."""

PLAN = """Plan task #{n} with me: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}`), kept there and nowhere else: don't look for its number in
another tracker or log it there. Change nothing yet: look into it, then ask me what you
need to know, one question at a time. When I approve the plan, write it as the task's note
(`tasks edit {n} --note-file FILE`). If the work is big, split it into tasks inside this one
(`tasks add --parent {n} --note "what done looks like" TITLE`), each one a piece a session can finish."""


# The task a task is in

def parent(task):
    line = task.line("RELATED-TO")
    if line is None or line.params.get("RELTYPE", "PARENT").upper() != "PARENT":
        return ""
    return line.value.strip()


def set_parent(task, uid):
    if uid:
        task.put(Line("RELATED-TO", {"RELTYPE": "PARENT"}, uid))
    else:
        task.remove("RELATED-TO")


# The project's folder, this computer's

def folders():
    try:
        return json.loads(FOLDERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def folder(lst):
    path = folders().get(lst["id"], "")
    return path if path and os.path.isdir(os.path.expanduser(path)) else ""


def set_folder(lst, path):
    every = folders()
    if path:
        full = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(full):
            raise ValueError(f"No such folder: {path}")
        every[lst["id"]] = full
    else:
        every.pop(lst["id"], None)
    store.write(FOLDERS, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


# The session

def config_dirs():
    """Claude Code's accounts: ~/.claude and the ~/.claude-* ones (topbar/scripts/claude-accounts finds them so too)"""
    home = Path.home()
    return [str(home / ".claude")] + sorted(glob.glob(str(home / ".claude-*")))


def transcript(sid):
    """The session's conversation file, or "" when it has none yet (started, nothing said)"""
    if not sid:
        return ""
    for conf in config_dirs():
        found = glob.glob(os.path.join(conf, "projects", "*", f"{sid}.jsonl"))
        if found:
            return found[0]
    return ""


def reader():
    if str(COMPANION) not in sys.path:
        sys.path.insert(0, str(COMPANION))
    import transcript as t
    return t


def thread(task):
    """[{role, kind, text, status?}] of the task's session, oldest first; [] without one"""
    path = transcript(task.get(SESSION))
    return reader().recent(path, "", 0) if path else []


def last_line(task):
    """The last line of the session's last reply, as the sessions bar shows it; "" without a session"""
    path = transcript(task.get(SESSION))
    if not path:
        return ""
    for line in reversed(reader().recent(path, "", 0)):
        if line["role"] == "assistant" and line["kind"] == "text":
            lines = [l.strip() for l in line["text"].splitlines() if l.strip()]
            return lines[-1] if lines else ""
    return ""


def prompt(kind, n, task):
    note = task.get("DESCRIPTION").strip()
    if len(note) > NOTE_CHARS:
        note = note[:NOTE_CHARS] + "…"
    return (PLAN if kind == "plan" else DO).format(n=n, title=task.get("SUMMARY"), note=note + "\n" if note else "")


GO_ON = "Go on with task #{n}."   # Continue with nothing written


def session_of(ref):
    """The task, its number and its session id (given now if it has none), in a project with a folder"""
    lst, path, task = store.find(ref)
    where = folder(lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder for Claude to work in on this computer: "
                         f"tasks folder {lst['name']!r} PATH sets one.")
    n = numbering.give(task)
    sid = task.get(SESSION)
    if not sid:
        sid = str(uuid.uuid4())
        task.put(Line(SESSION, {}, sid))
    if path.read_text(encoding="utf-8") != str(task):   # a number or a session given now
        store.save(path, task)
    return task, n, sid, where


def start(ref, kind="do", text=None):
    """A turn of the task's session inside Tasks (runs.py): the first with the task as its prompt, a later one with
    text, else Create plan's prompt again or "go on". kind: do or plan. Returns what was done."""
    task, n, sid, where = session_of(ref)
    resumed = bool(transcript(sid))
    if text is not None:
        said = text
    elif resumed and kind == "do":
        said = GO_ON.format(n=n)
    else:
        said = prompt(kind, n, task)
    runs.launch(sid, n, f"#{n} {task.get('SUMMARY')}"[:NAME_CHARS], where, kind, said)
    return {"number": n, "session": sid, "resumed": resumed, "dir": where, "kind": kind}


def terminal(ref):
    """The task's session in a terminal of its own (hypr/scripts/terminal-or-claude), resumed there: what the window
    doesn't do. Not while a turn runs inside Tasks: two of them would write one conversation."""
    task, n, sid, where = session_of(ref)
    if runs.running(sid):
        raise ValueError(f"#{n} has a turn running here: Stop it first, or wait for it to end.")
    resumed = bool(transcript(sid))
    argv = [str(TERMINAL), "--dir", where, "--name", f"#{n} {task.get('SUMMARY')}"[:NAME_CHARS], "--task", str(n)]
    argv += ["--resume", sid] if resumed else ["--session-id", sid, "--", prompt("do", n, task)]
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return {"number": n, "session": sid, "resumed": resumed, "dir": where}


def say(ref, text, address=""):
    """What the user wrote in the task's view, to its session: typed into its terminal when one shows it (address,
    from the sessions bar's data), kept for the next turn while one runs inside Tasks, else a turn with it"""
    _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if sid and runs.running(sid):
        runs.say(sid, text)
        return {"number": numbering.number(task), "typed": False, "queued": True}
    if address:
        if str(COMPANION) not in sys.path:
            sys.path.insert(0, str(COMPANION))
        import control
        control.type_text(address, text, True)
        return {"number": numbering.number(task), "typed": True}
    return dict(start(ref, last_mode(sid), text), typed=False, queued=False)


def last_mode(sid):
    """The mode of the session's last turn inside Tasks (an answer in a plan's talk stays in plan mode); do else"""
    if not sid:
        return "do"
    try:
        return json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8")).get("mode", "do")
    except (OSError, ValueError):
        return "do"


def permit(ref, allow):
    """Allow or Deny what the task's turn waits for (permit.py's question)"""
    _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if not sid:
        raise ValueError(f"#{numbering.number(task)} has no session.")
    ask = runs.answer(sid, allow)
    return {"number": numbering.number(task), "tool": ask["tool"], "allowed": allow}


def stop(ref):
    _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if not sid or not runs.running(sid):
        raise ValueError(f"#{numbering.number(task)} has no turn running.")
    runs.stop(sid)
    return {"number": numbering.number(task), "stopped": True}
