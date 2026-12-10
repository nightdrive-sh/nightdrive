#!/usr/bin/env python3
"""What an action's (or a build's) end tells: the signal tasks.action.ended (../signals.json), whose default rule
notifies, so the user may mute it or have a rule of their own. With no bus, `signals emit --or-notify` shows the same
notification; without Nightdrive's signals at all, a plain one."""

import json
import os
import subprocess

import signal_emit

ICON = "lucide:list-checks"
TAIL = 8            # the log's last lines a failure keeps
TEXT_MAX = 600      # characters of them: a notification's, and a signal is a small fact


def tail(out):
    lines = [x for x in out.rstrip().splitlines() if x.strip()]
    return "\n".join(lines[-TAIL:])[-TEXT_MAX:]


def data(aid, name, project, code, title, text, log, kind, by):
    return {"id": aid, "name": name, "project": project, "kind": kind, "result": "failed" if code else "ok",
            "code": code, "title": title, "text": text, "log": str(log or ""), "by": by or "user"}


def tell(*args):
    """data's arguments"""
    d = data(*args)
    if signal_emit.action_ended(d) or os.environ.get("NIGHTDRIVE_TASKS_NO_SIGNALS") \
            or os.environ.get("NIGHTDRIVE_BUILD_NO_NOTIFY"):
        return
    quiet = dict(stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    cmd = os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")
    try:
        subprocess.run([cmd, "emit", "tasks.action.ended", "--json", json.dumps(d, ensure_ascii=False), "--src",
                        signal_emit.SRC, "--key", d["id"], "-q", "--or-notify"], **quiet)
    except FileNotFoundError:
        try:
            subprocess.run(["notify-send", "-a", "Tasks", "-i", ICON, "--", d["title"], d["text"]], **quiet)
        except (OSError, subprocess.TimeoutExpired):
            pass
    except (OSError, subprocess.TimeoutExpired):
        pass
