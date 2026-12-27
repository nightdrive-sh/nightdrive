#!/usr/bin/env python3
"""The tasks Claude adds, told once (#4481). #4465's run added 15 tasks with `tasks add` in its shell, and each came
as a notification of its own ("Claude added task #N"): the task.added signal's default rule showed one per signal,
and the MCP tools' batching (config/mcp/batch.py) never saw a shell's command.

- **A Tasks run or a project manager** (its Claude Code session, CLAUDE_CODE_SESSION_ID, is one of runs/: a SID.json
  there) gets no notification: what it adds is written to SID.added.jsonl, and its thread shows it as a card where it
  happened, those in a row as one (added_card.py). The user is looking at that thread, or will be.
- **Any other Claude** (a terminal's, Ask Claude) gets the notification as before, but those that come close together
  from the same session (GAP) are one: each new one takes the last one's place (its stack tag), "Claude added 3
  tasks", Undo taking them all back.
- **The user's own** get none, as before.

The task.added signal still goes for each (signal_emit, cli.changed), so the user's own rules see every task. Its
default rule is `shown_by` Tasks (../signals.json): the bus leaves the notification to this module, which asks
`signals shows` first, so muting default:task.added or a rule of the user's that says "instead" still keeps it away.

    added.py notice JSON     the batch's notification, waiting for its buttons (a process of its own, spawned)
"""

import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import outside
import runs
import signal_emit
import store

GAP = 180               # s: a task added within this long of the session's last one joins its notification
LISTED = 4              # titles a batch's notification lists, the newest last; the rest are "…and N more"
TITLE_MAX = 200         # characters of a title in the card's file: its card shows it whole, on as many lines as it takes
LINE_MAX = 80           # and in the notification's body, a line each
BATCH = store.STATE / "added-notice.json"    # {who, at, tag, items}: the batch the last notification shows
TASKS = Path(__file__).resolve().parents[1] / "bin/tasks"
# A test's: the notification's process starts here, with the test's PATH (its stand-in notify-send), not in a unit
HERE_ENV = "NIGHTDRIVE_TASKS_NOTICE_HERE"


def short(title, most):
    """title in most characters, one cut ending in … after a whole word, so it doesn't read as the title (#6091)"""
    if len(title) <= most:
        return title
    cut = title[:most - 1]
    return (cut.rsplit(None, 1)[0] if len(cut.split()) > 1 else cut).rstrip(" ,;:–-") + "…"


def item(r):
    """What the card and the notification need of a task just added (cli.row with its undo)"""
    return {"id": r["id"], "number": r.get("number") or 0, "title": short(r.get("title") or "", TITLE_MAX),
            "undo": r.get("undo") or "", "at": round(time.time(), 3)}


def run_of():
    """The Tasks run (or project manager) whose session this is, by its session id: "" for any other"""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    if not sid or "/" in sid or sid.startswith("."):
        return ""
    return sid if runs.files(sid)["spec"].is_file() else ""


def told(r):
    """A task cli.py has just added: into its run's thread, or the notification. Nothing for the user's own"""
    if signal_emit.by() != "claude":
        return ""
    it = item(r)
    sid = run_of()
    if sid:
        to_thread(sid, it)
        return "thread"
    return "notice" if notice(it) else ""


def to_thread(sid, it):
    """One line on the run's SID.added.jsonl, appended whole: a run may add from two places at once (a shell, a tool)"""
    path = runs.files(sid)["added"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        # ASCII: a path whose name isn't UTF-8 (Files' card, #5471) is a lone surrogate, which a UTF-8 file refuses
        f.write(json.dumps(it) + "\n")


def read(sid):
    """The tasks a run added, and the things an app's conversation added (its ref, chat.added), oldest first; [] without
    any"""
    try:
        text = runs.files(sid)["added"].read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            it = json.loads(line)
        except ValueError:
            continue
        if isinstance(it, dict) and (it.get("id") or it.get("ref")) and isinstance(it.get("at"), (int, float)):
            out.append(it)
    return out


# --- the notification ------------------------------------------------------------------------------------------------

def may_notify():
    """Not from a test window's tasks (NIGHTDRIVE_TASKS_NO_SIGNALS) nor without a session bus (a test, a shell outside
    the session: no desktop to show it on), unless a test asks for it (HERE_ENV)"""
    if os.environ.get(HERE_ENV):
        return True
    return has_bus() and not os.environ.get("NIGHTDRIVE_TASKS_NO_SIGNALS")


def has_bus():
    """Whether a notification has a bus to go on. Without one `notify-send -w` says it failed and then waits for ever, so
    each add of a test's with a runtime folder of its own left its notice process behind (#5831)"""
    run = os.environ.get("XDG_RUNTIME_DIR")
    return bool(run) and (bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) or os.path.exists(os.path.join(run, "bus")))


def who():
    """Which session adds: its id (Claude Code gives it to its shell and its tools' servers), else the session found
    above this process (outside.caller), else none: each such one is a batch of its own"""
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or outside.caller().get("id") or ""


def join(it, now=None):
    """The batch this task belongs to, written down: the last one when the same session added it within GAP, else a
    new one with a tag of its own. Under a lock, as two adds may come at once"""
    now = time.time() if now is None else now
    me = who()
    BATCH.parent.mkdir(parents=True, exist_ok=True)
    with open(BATCH.with_name(BATCH.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            last = json.loads(BATCH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            last = {}
        same = (isinstance(last, dict) and me and last.get("who") == me
                and now - float(last.get("at") or 0) <= GAP and isinstance(last.get("items"), list))
        batch = dict(last, at=now, items=last["items"] + [it]) if same else \
            {"who": me, "at": now, "tag": uuid.uuid4().hex[:8], "items": [it]}
        store.write(BATCH, json.dumps(batch, ensure_ascii=False) + "\n")
    return batch


def notice(it):
    """The task's notification, joined to its session's last one: True when one is on its way"""
    if not may_notify():
        return False
    batch = join(it)
    args = ["notice", json.dumps({"tag": batch["tag"], "items": batch["items"]}, ensure_ascii=False)]
    if os.environ.get(HERE_ENV):
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())] + args, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        import due      # only here: due.py imports cli.py, which imports this
        due.spawn(args, Path(__file__).resolve())
    return True


def numbers(items):
    """The tasks' numbers to read: "#4466–#4480" for a run of them, else "#5, #7, #9" """
    ns = sorted({i["number"] for i in items if i.get("number")})
    if not ns:
        return ""
    if len(ns) > 2 and ns[-1] - ns[0] == len(ns) - 1:
        return f"#{ns[0]}–#{ns[-1]}"
    return ", ".join(f"#{n}" for n in ns)


def words(items):
    """(title, body) of the notification: one task as before, many as how many and which"""
    if len(items) == 1:
        one = items[0]
        return (f"Claude added task #{one['number']}" if one.get("number") else "Claude added a task"), short(one["title"], LINE_MAX)
    lines = [(f"#{i['number']} " if i.get("number") else "") + short(i["title"], LINE_MAX) for i in items[-LISTED:]]
    if len(items) > LISTED:
        lines.insert(0, f"…and {len(items) - LISTED} more")
    return f"Claude added {len(items)} tasks: {numbers(items)}", "\n".join(lines)


def shows(items):
    """Whether Nightdrive's rules let it show (`signals shows`, rules_shown.py): not when default:task.added is muted
    or a rule of the user's replaces it. Only a clear no (exit 1) keeps it away; without Nightdrive's signals it
    shows, unless the mute file says so (signal_emit.muted)"""
    last = items[-1]
    data = {**signal_emit.data_of({"id": last["id"], "number": last["number"], "title": last["title"],
                                    "list": "", "due": ""}, "claude"), "count": len(items)}
    cmd = os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")
    try:
        return subprocess.run([cmd, "shows", "task.added", "--json", json.dumps(data, ensure_ascii=False)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5).returncode != 1
    except (OSError, subprocess.SubprocessError):
        return not signal_emit.muted("task.added")


def overtaken(batch):
    """Whether a task joined the batch after this process was started: the newer one's process shows it all, and this
    one, should it come later (each is a process of its own), would put the shorter list back"""
    try:
        now = json.loads(BATCH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(now, dict) and now.get("tag") == batch.get("tag") and \
        len(now.get("items") or []) > len(batch["items"])


def tasks(*args):
    """The tasks command as the user's press: not Claude's, whatever environment this process has"""
    subprocess.run([str(TASKS), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, env=dict(os.environ, NIGHTDRIVE_TASKS_BY="user"))


def show(batch):
    """The batch's notification, in the last one's place (its tag), and what its buttons do: Open (a click) the task
    or the first of them, Do task for one, Undo all of them, newest first"""
    items = batch["items"]
    if not items or not shows(items) or overtaken(batch):
        return
    import due
    title, body = words(items)
    acts = [("default", "Open")] + ([("do", "Do task")] if len(items) == 1 and items[0].get("number") else []) + \
        ([("undo", "Undo")] if any(i.get("undo") for i in items) else [])
    pressed = due.notify(f"added-{batch['tag']}", title, body, acts)
    first = items[0]
    if pressed == "default":
        tasks("task", str(first["number"])) if first.get("number") else tasks("open")
    elif pressed == "do":
        tasks("do", str(first["number"]))
    elif pressed == "undo":
        for i in reversed(items):
            if i.get("undo"):
                tasks("restore", i["undo"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "notice":
        show(json.loads(sys.argv[2]))
    else:
        sys.exit("usage: added.py notice JSON")
