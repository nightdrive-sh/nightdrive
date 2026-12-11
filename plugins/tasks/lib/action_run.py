#!/usr/bin/env python3
"""A command action running (action_state.start, #5012): its command with bash in its folder, its output to its log (in
a terminal, to it), and how it ended kept and told (action_end.py).

    action_run.py ID FOLDER

FOLDER on another computer (HOST:PATH): over ssh there (action_ssh.py).
"""

import os
import signal
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import action_end    # noqa: E402
import action_ssh    # noqa: E402
import action_state  # noqa: E402
import action_store  # noqa: E402
import build         # noqa: E402
import file_lock     # noqa: E402
import remote        # noqa: E402
import store         # noqa: E402

HOLD_S = 5          # how long its lock may be had by another before it counts as another run


def project(action):
    return next((l["name"] for l in store.lists() if l["id"] == action["list"]), "")


def command(action, where):
    """subprocess.run's command and folder"""
    if remote.parse(where):
        return {"args": action_ssh.argv(where, action["command"], action["terminal"])}
    return {"args": ["bash", "-c", action["command"]], "cwd": where}


def in_terminal(action, where):
    # ^C is the command's to take: this stays to write how it ended. A handler, not SIG_IGN, which it would inherit
    signal.signal(signal.SIGINT, lambda *_: None)
    return subprocess.run(**command(action, where)).returncode


def in_background(action, where, log):
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"# {action['name']} · {datetime.now():%Y-%m-%d %H:%M} · {where}\n$ {action['command']}\n")
        f.flush()
        try:
            return subprocess.run(**command(action, where), stdin=subprocess.DEVNULL, stdout=f,
                                  stderr=subprocess.STDOUT).returncode
        except OSError as e:
            f.write(f"{e}\n")
            return 127


def output(log, command):
    """What the command printed: the log without its own two lines at the top"""
    try:
        said = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return said.partition(f"\n$ {command}\n")[2]


def run(aid, where):
    action = action_store.by_id(aid)
    if not action or action["kind"] != action_store.COMMAND:
        sys.exit(f"No command action {aid}.")
    action_state.LOGS.mkdir(parents=True, exist_ok=True)
    try:
        lock = file_lock.take(action_state.lock_path(aid), HOLD_S)  # noqa: F841 - kept open while it runs
    except file_lock.Busy:
        sys.exit(f"{action['name']} is running already.")
    with store.locked():
        st = action_state.of(aid)
        running = {**(st.get("running") or {"at": build.now()}), "pid": os.getpid()}
        st["running"] = running
        action_state.save(aid, st)
    log = None if action["terminal"] else action_state.log_path(aid)
    code = in_background(action, where, log) if log else in_terminal(action, where)
    lost = action_ssh.lost(where, code)
    if lost and log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"{lost}\n")
    said = action_end.tail(output(log, action["command"])) if log else lost
    with store.locked():
        st = action_state.of(aid)
        st.pop("running", None)
        st["last"] = {"at": running["at"], "ended": build.now(), "code": code, "tail": said if code else "",
                      **({"lost": True} if lost else {})}
        action_state.save(aid, st)
    where_said = project(action)
    action_end.tell(aid, action["name"], where_said, code,
                    f"{action['name']} was cut off" if lost else f"{action['name']} failed (exit {code})" if code
                    else f"{action['name']} done",
                    said or where_said if code else where_said, log, action["kind"], running.get("by"))
    return code


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: action_run.py ID FOLDER")
    sys.exit(run(sys.argv[1], sys.argv[2]) & 0xFF)
