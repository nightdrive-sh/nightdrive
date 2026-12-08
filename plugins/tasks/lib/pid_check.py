#!/usr/bin/env python3
"""Whether a run's pid file (SID.pid, SID.hold) still names its own process (#4704). The files live in
~/.local/state and outlive a power cut or a crash that gave turn.py no time to remove them; os.kill(pid, 0) alone
then took any process that got the same number for the run's, and the run showed running for good: Do task refused,
messages waited for a turn that never came, and Stop without systemd sent SIGTERM to that process. A pid counts only
while its command line is our script's with the session's id after it ([python, turn.py, SID], [python, mirror.py,
SID]): on Linux from /proc/PID/cmdline, elsewhere (a macOS host, remote_agent) from ps. A file that names another
process, or none, is removed, unless it changed meanwhile (a turn starting writes its own).

Standard library and Python 3.9 only: it goes to another computer with turn.py (remote.BUNDLE)."""

import json
import os
import subprocess

SCRIPTS = ("turn.py", "mirror.py")
PROC = "/proc"          # a test points it elsewhere, as on a macOS host


def _argv(pid):
    """The process's arguments: [] when it has gone (or is a zombie), None when that can't be read here"""
    try:
        with open(f"{PROC}/{pid}/cmdline", "rb") as f:
            raw = f.read()
        return [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
    except FileNotFoundError:
        if os.path.isdir(f"{PROC}/self"):
            return []           # /proc is there and the process isn't
    except OSError:
        return None
    # No /proc (macOS): ps gives the command as one line, its arguments joined by spaces
    try:
        p = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="], capture_output=True, text=True,
                           timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    line = p.stdout.strip()
    return line.split(" ") if line else []


def ours(pid, sid, scripts=SCRIPTS):
    """Whether pid is one of scripts running for session sid"""
    if not pid or pid <= 0 or not sid:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return False            # another user's: ours run as us
    except OSError:
        return False
    args = _argv(pid)
    if args is None:
        return True             # alive and not to be told apart: as before
    # Joined as ps gives it, so a path with a space reads alike on both: the script, by name or path, then the id
    line = " " + " ".join(args) + " "
    return any(f"{lead}{s} {sid} " in line for s in scripts for lead in (" ", "/"))


def read(path, sid, scripts=SCRIPTS, clean=True):
    """What a pid file says while its process is ours: {"pid": N} for SID.pid, the whole {pid, tasks} for SID.hold;
    else None, and the file removed when clean (and it hasn't changed since it was read)"""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    try:
        text = raw.decode("utf-8")
        data = json.loads(text) if path.suffix == ".hold" else {"pid": int(text.strip())}
        pid = int(data["pid"])
    except (ValueError, KeyError, TypeError):
        return None             # half written, or not ours to judge: left alone
    if ours(pid, sid, scripts):
        return data
    if clean:
        try:
            if path.read_bytes() == raw:
                path.unlink()
        except OSError:
            pass
    return None


def pid(path, sid, scripts=SCRIPTS, clean=True):
    """The pid of read(), 0 when none"""
    return int((read(path, sid, scripts, clean) or {}).get("pid") or 0)
