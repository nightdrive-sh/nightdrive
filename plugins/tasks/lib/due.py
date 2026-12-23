#!/usr/bin/env python3
"""Due tasks' notifications: nightdrive-tasks-due.timer runs `tasks due` every minute, and each task whose time has
come gets a notification with Done and Later, once for each due time it has (Later moves it on, so it comes again).

    due.py check        notify what has come due since the last check (the timer's)
    due.py notice ID    one task's notification, waiting for its buttons (a process of its own)

A task due on a day without a time comes at when.MORNING, unless it was made after that (made_too_late). Many at once (a computer that was off) come as one
notification that opens the window, not a wall of them. Each notification waits in a unit of its own (spawn): the
timer's service ends at once, and would take a child of its own with it.

On Nightdrive's signal bus (#3777) each is a task.due signal, and the bus shows its notification: the catalogue's
default rule (../signals.json), the same one with the same buttons, which the user can mute or replace. Here only
when the bus didn't take them, or many came at once (that one follows the mute of default:task.due).
"""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import cli
import heads
import ics
import numbering
import signal_emit
import store
import when

SEEN = store.STATE / "notified.json"   # {uid: the due time it was notified for}
ONE_BY_ONE = 3                         # more due at once come as one notification
ICON = "lucide:list-checks"
TASKS = Path(__file__).resolve().parents[1] / "bin/tasks"
CARRY = ("NIGHTDRIVE_TASKS_DIR", "NIGHTDRIVE_TASKS_CONFIG", "XDG_DATA_HOME", "XDG_STATE_HOME")   # store.py's folders


def read_seen():
    return store.kept(SEEN)


def maybe_due(now):
    """[(list, task)] of the open tasks that may be due, the only ones read whole (#5776). Two days of margin: heads keeps
    the day as it was here when the task was read, and a due in another zone moves when the computer does"""
    read = [(lst, heads.task(path)) for lst, path in heads.due_by(now.date() + timedelta(days=2))]
    return [(lst, task) for lst, task in read if task is not None]      # None: gone since


def check():
    now = datetime.now()
    seen = read_seen()
    due, alive = [], {}
    for lst, task in maybe_due(now):
        uid, at = task.get("UID"), task.time("DUE")
        if not uid or at is None or cli.is_done(task):
            continue
        key = ics.as_text(at)
        if made_too_late(task, at):
            continue
        if when.due_at(at) <= now and seen.get(uid) != key:
            due.append((lst, task))
        if when.due_at(at) <= now:
            alive[uid] = key
    # Only the tasks still due are remembered: one done or moved on is notified again if it comes due again
    store.write(SEEN, json.dumps(alive))
    # Each as task.due: the bus shows its notification (the catalogue's default rule, #3777), one by one when no
    # more than ONE_BY_ONE came. With no bus to take them, the notifications are shown here, as before
    told = [signal_emit.due(cli.row(lst, task, now), len(due)) for lst, task in due]
    due = [task for _, task in due]
    on_bus = bool(due) and all(told)
    if len(due) > ONE_BY_ONE:
        # Many at once are no signal of their own: shown here, unless task.due's notification is muted
        if not (on_bus and signal_emit.muted("task.due")):
            spawn(["many", f"{len(due)} tasks are due", many_body(due)])
    elif not on_bus:
        for task in due:
            spawn(["notice", task.get("UID")])


def made_too_late(task, at):
    """A task due on a day without a time, made after that day's MORNING (a new task in the window is due today): its
    reminder is for a time ahead of it, not for the moment it was made, so it gets none (#3889). One with a time, or
    made before its morning, comes as ever; Later moves it to a day ahead, which comes."""
    if isinstance(at, datetime):
        return False
    made = task.time("CREATED")
    if made is None:
        return False
    if not isinstance(made, datetime):
        made = datetime.combine(made, datetime.min.time())
    return made >= when.due_at(at)


def many_body(due):
    titles = [t.get("SUMMARY") for t in due]
    return "\n".join(titles[:5]) + (f"\n…and {len(titles) - 5} more" if len(titles) > 5 else "")


def spawn(args, script=None):
    """The notification waits for its buttons in a unit of its own. systemd-run is waited for (it returns once the
    unit is there): left running as a child, it was killed with the timer's oneshot service before it got there, and
    about every other notification was lost (#3326, as unit-failed's in #3313). Without a user manager (a container, a
    shell outside the session) a process of its own instead. script: another module's own (added.py's notice)."""
    cmd = [sys.executable, str(script or Path(__file__).resolve())] + args
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("systemd-run"):
        # The unit starts from the user manager's environment: carry over which tasks these are
        env = [f"--setenv={k}={os.environ[k]}" for k in CARRY if k in os.environ]
        try:
            if subprocess.run(["systemd-run", "--user", "--collect", "--quiet", *env, "--"] + cmd, timeout=20,
                              **quiet).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            return   # started, probably: a second one would show it twice
        except OSError:
            pass
    subprocess.Popen(cmd, start_new_session=True, **quiet)


def notify(tag, summary, body, actions):
    """The action pressed, or None once the row has gone (dismissed, replaced, expired)"""
    cmd = ["notify-send", "-a", "Tasks", "-i", ICON, "-h", f"string:x-dunst-stack-tag:tasks-{tag}", "-w"]
    for key, name in actions:
        cmd += ["-A", f"{key}={name}"]
    try:
        # -- first: a title that starts with - (--app-name=Mail) is the text, not an option (#1863)
        out = subprocess.run(cmd + ["--", summary, body], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True).stdout
    except OSError:
        return None
    return out.strip() or None


def notice(uid):
    try:
        _, _, task = store.find(uid)
    except store.NotFound:
        return
    due = task.time("DUE")
    note = task.get("DESCRIPTION").split("\n")[0]
    body = "\n".join(x for x in [when.label(due), note] if x)
    pressed = notify(uid, task.get("SUMMARY") or "A task is due", body,
                     [("default", "Open"), ("done", "Done"), ("later", "Later")])
    # Through the command, so the open window shows the change too
    if pressed == "done":
        # Your press, not Claude's ready (#4054), whatever environment this timer inherited
        done = subprocess.run([str(TASKS), "done", uid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL, env=dict(os.environ, NIGHTDRIVE_TASKS_BY="user"))
        # Refused: it has open tasks inside (#4084), which a notification can't ask about. The window does
        if done.returncode and numbering.number(task):
            subprocess.run([str(TASKS), "done-here", str(numbering.number(task))])
    elif pressed == "later":
        subprocess.run([str(TASKS), "snooze", uid], stdout=subprocess.DEVNULL)
    elif pressed == "default":
        subprocess.run([str(TASKS), "open"])


def many(summary, body):
    if notify("many", summary, body, [("default", "Open")]) == "default":
        subprocess.run([str(TASKS), "open"])


if __name__ == "__main__":
    cmd, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "check" and not rest:
        check()
    elif cmd == "notice" and len(rest) == 1:
        notice(rest[0])
    elif cmd == "many" and len(rest) == 2:
        many(*rest)
    else:
        sys.exit("usage: due.py check | notice ID | many SUMMARY BODY")
