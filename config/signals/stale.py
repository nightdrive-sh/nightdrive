#!/usr/bin/env python3
"""The signal units whose code changed since they started (#4689): `python3 -I config/signals/stale.py` prints them,
one a line, for link.sh to try-restart.

The broker and the sensors are long-running Pythons: they keep the code they started with, and `systemctl enable
--now` doesn't restart one that runs, so after `nightdrive update` they ran the old code (and the broker its old
catalogue) until the next login, while the commands and the rules' runner were already new. Restarting them on every
link.sh isn't right either: a restart empties the bus's history and makes the sensors send their states again. So a
unit is restarted only when a file it may load is newer than its start: git writes the files a pull changes, and
leaves the others' times alone.

What a unit may load is its entry file's imports, followed through the folders the bus's code puts on sys.path
(config/signals, its sensors, topbar/scripts, hypr/scripts, the apps' kit), at any depth in the file: a lazy import counts
too. Over-counting costs
one restart more; a missed file is a stale process, so a file loaded otherwise (by its path) goes in EXTRA."""
import ast
import os
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))

# unit -> its entry file, as bin/nightdrive's `signals broker|logind|…` runs it (stale_test.py checks both agree)
UNITS = {
    "nightdrive-signals.service": "config/signals/broker.py",
    "nightdrive-signals-logind.service": "config/signals/sensors/logind.py",
    "nightdrive-signals-hyprland.service": "config/signals/sensors/hyprland.py",
    "nightdrive-signals-pipewire.service": "config/signals/sensors/pipewire.py",
    "nightdrive-signals-devices.service": "config/signals/sensors/devices.py",
    "nightdrive-signals-downloads.service": "config/signals/sensors/downloads.py",
    "nightdrive-signals-journal.service": "config/signals/sensors/journal.py",
    "nightdrive-signals-graphics.service": "config/signals/sensors/graphics.py",
}
# Folders a bare `import name` is looked up in, besides the importing file's own
PATHS = ["config/signals", "config/signals/sensors", "config/topbar/scripts", "config/hypr/scripts", "config/quickshell/kit"]
# Files loaded by their path rather than imported, or from a folder the bus puts on sys.path only for a moment
EXTRA = {
    "config/signals/sensors/journal.py": ["config/hypr/scripts/crash-report"],
    "config/signals/catalog.py": ["config/mcp/areas.py"],   # its Access areas, read with each catalogue load
}


def imported(path):
    """The top-level module names a file imports, anywhere in it (relative imports aren't used here)."""
    try:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
    except (OSError, SyntaxError, ValueError):
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def closure(entry, repo=REPO):
    """The repo's files an entry file may load (its own included), as absolute paths."""
    dirs = [os.path.join(repo, d) for d in PATHS]
    seen, todo = set(), [os.path.join(repo, entry)]
    while todo:
        path = todo.pop()
        if path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        todo += [os.path.join(repo, x) for x in EXTRA.get(os.path.relpath(path, repo), [])]
        for name in imported(path):
            for d in [os.path.dirname(path)] + dirs:
                f = os.path.join(d, name + ".py")
                if os.path.isfile(f):
                    todo.append(f)
                    break
    return seen


def newest(entry, repo=REPO, unit=None):
    """The latest change time among the files an entry may load, and its unit file (a new ExecStart or Environment
    reaches a running process only by a restart): 0 when there are none."""
    times = []
    extra = [os.path.join(repo, "config/systemd/user", unit)] if unit else []
    for f in list(closure(entry, repo)) + extra:
        try:
            times.append(os.stat(f).st_mtime)
        except OSError:
            pass
    return max(times, default=0)


def started(units):
    """{unit: its main process's start as a Unix time} for the ones running now (systemd's own record of it)."""
    try:
        out = subprocess.run(["systemctl", "--user", "show", "--timestamp=unix",
                              "-p", "Id,ActiveState,ExecMainStartTimestamp", *units],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    got = {}
    for block in out.split("\n\n"):
        p = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        t = p.get("ExecMainStartTimestamp", "").lstrip("@")
        if p.get("ActiveState") == "active" and t.isdigit():
            got[p.get("Id", "")] = int(t)
    return got


def stale(starts, repo=REPO):
    """The units in starts whose code is newer than their start, in UNITS' order."""
    # Whole seconds, as systemd gives the start: a file written in the second the unit started counts as newer, as it
    # may have come after it (one restart more rather than a stale process)
    return [u for u, entry in UNITS.items() if u in starts and int(newest(entry, repo, u)) >= starts[u]]


if __name__ == "__main__":
    for u in stale(started(list(UNITS))):
        print(u)
