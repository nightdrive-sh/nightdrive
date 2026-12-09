#!/usr/bin/env python3
"""A build running (build.py's start, #4393): the repo's command with bash in its checkout, its output to the log, and
what its end leaves.

    build_run.py CHECKOUT

Good (exit 0): the build is the last one (its start's time and commit, the number it printed), each task it took in
gets a note line ("TestFlight build 142, 8ba4dd5c1") and its steps that send such a build ticked, and the count starts
again. Failed: the last good build stays, so its tasks are still new, and the failure is kept with the log's tail.
Either way a notification says so (NIGHTDRIVE_BUILD_NO_NOTIFY=1: none, the tests').
"""

import fcntl
import os
import re
import subprocess
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build      # noqa: E402
import ics        # noqa: E402
import steps      # noqa: E402
import store      # noqa: E402
import track      # noqa: E402

TAIL = 8            # the log's last lines a failure's notification and state keep
# The build's number as a build script prints it ("==> build number: 142", "Build 142"): the last one printed
NUMBER = re.compile(r"build[ _-]?(?:number)?\s*[:#=]?\s*(\d+)\b", re.IGNORECASE)
ICON = "lucide:list-checks"
HOLD_S = 5          # how long its lock may be had by another before it counts as another build


def number_in(out):
    found = NUMBER.findall(out)
    return found[-1] if found else ""


def tail(out):
    lines = [x for x in out.rstrip().splitlines() if x.strip()]
    return "\n".join(lines[-TAIL:])


def sends(step, name, command):
    """Whether one of the user's steps is to send such a build: it names the build or runs its command"""
    words = (step["text"] + " " + step["cmd"]).lower()
    return name.lower() in words or (command and command.lower() in words)


def note_tasks(numbers, name, command, line):
    """Each task the build took in: the line added to its note, its steps for this build ticked"""
    for n in numbers:
        with store.locked():
            try:
                _, path, task = store.find(str(n))
            except (store.NotFound, ValueError):
                continue            # trashed since it landed
            track.append_note(task, line)
            kept = steps.of(task)
            for s in kept:
                if not s["done"] and sends(s, name, command):
                    s["done"] = ics.stamp()
            steps.put(task, kept)
            store.save(path, task)


def notify(summary, body):
    if os.environ.get("NIGHTDRIVE_BUILD_NO_NOTIFY"):
        return
    try:
        subprocess.run(["notify-send", "-a", "Tasks", "-i", ICON, "--", summary, body], timeout=10,
                       stdin=subprocess.DEVNULL, capture_output=True)
    except (OSError, subprocess.TimeoutExpired):
        pass


def hold(top):
    """build.alive's sign that this build runs: its lock, held until the process ends (its fd closed by the kernel,
    whatever the end). Not passed on to the build's own command, which may leave a daemon behind"""
    path = build.lock_path(top)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    until = time.monotonic() + HOLD_S
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            # A status's probe holds it for an instant (build.alive): only a build that lasts is another's
            if time.monotonic() >= until:
                sys.exit(f"A build for {top} is running already.")
            time.sleep(0.05)


def run(top):
    cfg = build.configs().get(top)
    if not cfg:
        sys.exit(f"No build for {top}.")
    lock = hold(top)    # noqa: F841 - kept open while it runs
    with store.locked():
        state = build.states().get(top, {})
        running = state.get("running") or {"at": build.now(), "commit": "", "tasks": []}
        running["pid"] = os.getpid()
        state["running"] = running
        build.save_state(top, state)
    log = build.log_path(top, cfg)
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"# {cfg['name']} · {build.repo_name(top)} · {datetime.now():%Y-%m-%d %H:%M}\n$ {cfg['command']}\n")
        f.flush()
        try:
            code = subprocess.run(["bash", "-c", cfg["command"]], cwd=top, stdin=subprocess.DEVNULL, stdout=f,
                                  stderr=subprocess.STDOUT).returncode
        except OSError as e:
            f.write(f"{e}\n")
            code = 127
    out = log.read_text(encoding="utf-8", errors="replace")
    name, tasks, commit = cfg["name"], running.get("tasks", []), running.get("commit", "")
    n = number_in(out) if code == 0 else ""
    with store.locked():        # as it is now: --mark-built may have come while it ran
        state = build.states().get(top, {})
        state.pop("running", None)
        if code == 0:
            state["last"] = {"at": running["at"], "commit": commit, "number": n, "tasks": tasks}
            state.pop("failed", None)
        else:
            state["failed"] = {"at": running["at"], "code": code, "tail": tail(out)}
        build.save_state(top, state)
    if code == 0:
        line = f"{name} build {n}, {commit[:9]}" if n else f"{name} build, {commit[:9]}"
        note_tasks(tasks, name, cfg["command"], line)
        notify(f"{name} {n} done" if n else f"{name} done",
               (", ".join(f"#{x}" for x in tasks) or "No new tasks") + f" · {build.repo_name(top)}")
    else:
        notify(f"{name} failed", tail(out) or f"exit {code}: {log}")
    return code


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build_run.py CHECKOUT")
    sys.exit(run(sys.argv[1]))
