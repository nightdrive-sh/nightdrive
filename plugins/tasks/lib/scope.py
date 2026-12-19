#!/usr/bin/env python3
"""A window Tasks opens (a session's terminal) in a scope of its own, as the desktop starts its apps (#5507).

Whoever asks for the terminal may run in a systemd unit: the project manager's turn is one (turn.py), and so is a
Tasks run's. A process started from it, setsid or not, stays in that unit's cgroup, and when the turn ends systemd
stops everything left there: the terminal closed a few seconds after it opened. `systemd-run --user --scope` moves the
command into a scope of its own under app.slice before it runs, with the caller's environment as it is (a scope, unlike
a service, keeps it), so the terminal lives on after its caller.

Without the user's systemd (no systemd-run, or no manager on XDG_RUNTIME_DIR: a test's throwaway home, a container)
the command runs as it is given."""

import os
import shutil
import subprocess
import time
from pathlib import Path

SLICE = "app.slice"     # where the desktop's own apps run
MOVED_WAIT = 3.0        # seconds for systemd-run to move into its scope: the caller's unit may end right after


def has_manager():
    """The user's systemd answers on XDG_RUNTIME_DIR: systemd-run --user reaches it through its private socket"""
    run = os.environ.get("XDG_RUNTIME_DIR")
    return bool(run and shutil.which("systemd-run") and (Path(run) / "systemd/private").exists())


def apart(argv):
    """argv to start in a scope of its own; argv itself without the user's systemd"""
    if not has_manager():
        return list(argv)
    return ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--slice={SLICE}", "--", *argv]


def cgroup(pid="self"):
    try:
        return Path(f"/proc/{pid}/cgroup").read_text()
    except OSError:
        return ""


def start(argv, **popen):
    """Popen argv apart from the caller's unit, returning once it has left it (or ended): a caller that ends at once
    would otherwise take systemd-run with it before the scope is there"""
    argv = apart(argv)
    p = subprocess.Popen(argv, **popen)
    if argv[:1] != ["systemd-run"]:
        return p
    ours, end = cgroup(), time.monotonic() + MOVED_WAIT
    while p.poll() is None and cgroup(p.pid) in (ours, "") and time.monotonic() < end:
        time.sleep(0.02)
    return p
