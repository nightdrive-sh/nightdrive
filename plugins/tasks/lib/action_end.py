#!/usr/bin/env python3
"""What an action's (or a build's) end tells. First Tasks' window, which shows it itself when it is open (app/
ActionsMenu.ended, #5050) and says whether the user has it in front of them. Then the signal tasks.action.ended
(../signals.json), whose default rule notifies, so the user may mute it or have a rule of their own; not when the window
in front showed it (seen). With no bus, `signals emit --or-notify` shows the same notification; without Nightdrive's
signals at all, a plain one.

What the action printed is never in it: it may hold people's data, and a notification reaches the lock screen and the
phone. Its Open shows it, in Tasks."""

import json
import os
import subprocess
from pathlib import Path

import action_log
import signal_emit

ICON = "lucide:list-checks"
TAIL = 8            # the log's last lines a failure keeps in its state
TEXT_MAX = 600      # characters of them
APP = Path(__file__).resolve().parent.parent / "app"
IPC_S = 5           # how long the window may take to answer: the notification waits for it


def tail(out):
    lines = [x for x in out.rstrip().splitlines() if x.strip()]
    return "\n".join(lines[-TAIL:])[-TEXT_MAX:]


def data(action, project, code, title, text, log, by):
    return {"id": action["id"], "name": action["name"], "project": project, "kind": action["kind"],
            "result": "failed" if code else "ok", "code": code, "title": title, "text": text, "log": str(log or ""),
            "by": by or "user"}


def window(d, action):
    """Tasks' window told, if it is open: whether it is in front, and so has shown it. Without XDG_RUNTIME_DIR (a
    test's bare environment) there is none to tell, and the user's own must not be reached through /run/user/UID"""
    if not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    given = {k: d[k] for k in ("id", "title", "result")}
    given.update(printed=action_log.printed(d["log"], action["command"]), show=bool(action.get("show_result")))
    try:
        p = subprocess.run(["qs", "ipc", "--any-display", "-p", str(APP), "call", "tasks", "actionEnded",
                            json.dumps(given)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=IPC_S)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0 and p.stdout.strip() == "seen"


def tell(action, *args):
    """data's arguments"""
    d = data(action, *args)
    d["seen"] = window(d, action)
    if signal_emit.action_ended(d) or os.environ.get("NIGHTDRIVE_TASKS_NO_SIGNALS") \
            or os.environ.get("NIGHTDRIVE_BUILD_NO_NOTIFY"):
        return
    quiet = dict(stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    cmd = os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")
    try:
        subprocess.run([cmd, "emit", "tasks.action.ended", "--json", json.dumps(d, ensure_ascii=False), "--src",
                        signal_emit.SRC, "--key", d["id"], "-q", "--or-notify"], **quiet)
    except FileNotFoundError:
        if d["seen"]:
            return
        try:
            subprocess.run(["notify-send", "-a", "Tasks", "-i", ICON, "--", d["title"], d["text"]], **quiet)
        except (OSError, subprocess.TimeoutExpired):
            pass
    except (OSError, subprocess.TimeoutExpired):
        pass
