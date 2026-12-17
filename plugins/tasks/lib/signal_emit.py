"""Tasks on the signal bus (docs/signals.md, signals.json, Dashboard #3770): task.added, task.done, task.snoozed and
task.trashed from cli.py's changes (the window and Claude's tools both run it), task.due from the minute timer,
task.asking from a run's permit.py, tasks.action.ended from a project's actions.

Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails, so a
change never depends on the bus. Kept to the standard library: Tasks works without the rest of Nightdrive.
"""

import json
import os
import socket
import time
import uuid

SRC = "tasks"
FIELD_MAX = 300   # characters of a title in a signal: a fact, not the whole note
# Who the window says it is (app/Cli.qml), taken out of the environment at once: a Claude session the window's Do task
# starts (work.py, runs.py) must not inherit "user" for its own tasks_add and `tasks add`
SAID = os.environ.pop("NIGHTDRIVE_TASKS_BY", "")


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID. NIGHTDRIVE_TASKS_NO_SIGNALS: a test
    window on a tasks dir of its own (a test window's), which needs the desktop's XDG_RUNTIME_DIR for Wayland but whose
    changes are no real tasks for the user's rules"""
    if os.environ.get("NIGHTDRIVE_TASKS_NO_SIGNALS"):
        return None
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def by():
    """Who made the change: Claude's tools run the command with NIGHTDRIVE_MCP set (config/mcp), and a Claude Code
    session's own shell (its `tasks add`) has CLAUDECODE; else the user. The window says user itself
    (NIGHTDRIVE_TASKS_BY, app/Cli.qml): one started from a Claude session's shell inherits its CLAUDECODE, and the
    user's own changes there would read as Claude's (#3889)"""
    if SAID in ("user", "claude"):
        return SAID
    return "claude" if os.environ.get("NIGHTDRIVE_MCP") or os.environ.get("CLAUDECODE") else "user"


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    path = socket_path()
    if path is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def data_of(r, who=None):
    """A task's signal data from its row (cli.row): {id, number, title, list, due, by}. number names it to a person
    and to `tasks task N` (task.added's notification opens it there, #3889)"""
    d = {"id": r["id"], "number": r.get("number") or 0, "title": (r["title"] or "")[:FIELD_MAX], "list": r["list"],
         "due": r["due"] or ""}
    if who:
        d["by"] = who
    return d


def change(topic, r):
    """A change made through cli.py; the id is the key, so a rule can follow one task. undo is the change's own
    (tasks restore UNDO): task.added's notification offers it, in place of the Undo Claude's tools showed (#3889)"""
    return send(topic, {**data_of(r, by()), **({"undo": r["undo"]} if r.get("undo") else {})}, key=r["id"])


def due(r, batch=1):
    """A task whose time has come (due.check), once per due time. Its notification is the catalogue's default rule
    (../signals.json, #3777): text is its body (when it was due, the note's first line), batch how many came due in
    the same minute (more than due.ONE_BY_ONE come as one notification, due.py's own)."""
    note = (r.get("note") or "").split("\n")[0][:FIELD_MAX]
    text = "\n".join(x for x in [r.get("due_label") or "", note] if x)
    return send("task.due", {**data_of(r), "text": text, "batch": batch}, key=r["id"])


def asking(number, name, sid, tool, given):
    """A run's turn waits for the user (permit.py, #4361): a question with choices (AskUserQuestion: its first question
    as what) or Allow / Deny for a tool (only its name: a command may hold what the phone's lock screen shouldn't
    show). Companion's push takes it to the phone while nobody is at the computer; sid is the run's session."""
    question = ""
    if tool == "AskUserQuestion":
        qs = given.get("questions") if isinstance(given, dict) else None
        first = qs[0] if isinstance(qs, list) and qs and isinstance(qs[0], dict) else {}
        question = str(first.get("question") or "")[:FIELD_MAX]
    return send("task.asking", {"number": number or 0, "name": (name or "")[:FIELD_MAX], "sid": sid,
                                "reason": "question" if tool == "AskUserQuestion" else "permission",
                                "tool": tool[:FIELD_MAX], "what": question}, key=sid)


def action_ended(data):
    """A project's action or build that ended (action_end.py, #5012); its id is the key, so a rule can follow one"""
    return send("tasks.action.ended", data, key=data["id"])


def muted(topic):
    """Whether the user muted TOPIC's default notification (`nightdrive rules mute default:TOPIC`): Nightdrive's
    rules_defaults.muted, read here so Tasks needs nothing of Nightdrive's"""
    try:
        with open(os.path.expanduser("~/.local/state/nightdrive/rules-defaults.json"), encoding="utf-8") as f:
            return "default:" + topic in json.load(f).get("muted", [])
    except (OSError, ValueError, AttributeError, TypeError):
        return False
