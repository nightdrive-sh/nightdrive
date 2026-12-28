#!/usr/bin/env python3
"""Companion's server restarted after an update, for link.sh: `python3 -I config/companion/lib/stale_server.py` (#6197).

A running server has the list of the desktop's files the page shares (sharedjs.py FILES) from its start, but reads the
files as they are now: a shared file that imports a new one is then served without it, and the page's Tasks shows nothing.
So it is restarted when a Python file of its is newer than its start. Not while something started from the phone still
runs under it (a restart ends that too): then it says the command instead."""
import os
import subprocess
import sys

LIB = os.path.dirname(os.path.realpath(__file__))
UNIT = "nightdrive-companion.service"
CGROUPS = "/sys/fs/cgroup"


def newest(lib=LIB):
    """The latest change among the server's own files, tests left out"""
    return max((e.stat().st_mtime for e in os.scandir(lib) if e.name.endswith(".py") and not e.name.endswith("_test.py")),
               default=0)


def running():
    """(its start as a Unix time, how many processes run under it), or None when it doesn't run"""
    out = subprocess.run(["systemctl", "--user", "show", "--timestamp=unix", "-p",
                          "ActiveState,ExecMainStartTimestamp,ControlGroup", UNIT],
                         capture_output=True, text=True, timeout=10).stdout
    p = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    start = p.get("ExecMainStartTimestamp", "").lstrip("@")
    if p.get("ActiveState") != "active" or not start.isdigit():
        return None
    with open(f"{CGROUPS}{p.get('ControlGroup', '')}/cgroup.procs", encoding="ascii") as f:
        return int(start), len(f.read().split())


def main():
    try:
        now = running()
        # Whole seconds, as systemd gives the start: a file of the same second may have come after it
        if not now or int(newest()) < now[0]:
            return
        if now[1] > 1:
            print(f"companion   runs its old code, and something started from it still runs: once that is done, "
                  f"systemctl --user restart {UNIT}")
        elif subprocess.run(["systemctl", "--user", "try-restart", UNIT], timeout=60).returncode == 0:
            print(f"restarted   {UNIT} (new code)")
    except (OSError, subprocess.SubprocessError) as e:
        print(f"companion   not checked for old code: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
