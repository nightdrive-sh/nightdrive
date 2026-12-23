"""What a turn's start and its Claude's end mean for the task it works on, told by turn.py. turn.py keeps away from Tasks'
store (a unit starts with the user manager's environment), so each is a command run with the spec's (env): the caller's
tasks folder. Not for a session with no task (a project manager's), nor on another computer: its store isn't the task's,
and Tasks makes no worktree there."""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAKEN_ENV = "NIGHTDRIVE_TAKEN"      # turn.TAKEN_ENV: set where the run is on another computer


def began(spec, env):
    """A turn with a prompt is more work: its task neither ready nor done any more (began.py, #4235), the queue's turn
    too, which nothing in Tasks starts. Not an Ask turn, which only reads. Tasks itself did it for another computer's,
    as the message was written"""
    if spec.get("mode") != "ask":
        run("began.py", spec, env, 20)


def ended(spec, env):
    """The task's Claude has ended: its worktree's sandbox goes down (sandbox_end.py, #5849). After the pid file has gone,
    so the task shows as ended meanwhile; a new turn waits for it (one_run's lock)"""
    run("sandbox_end.py", spec, env, 60)


def run(script, spec, env, limit):
    if not spec.get("number") or os.environ.get(TAKEN_ENV):
        return
    try:
        subprocess.run([sys.executable, str(HERE / script), str(spec["number"])], env=env, timeout=limit,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass    # the turn goes on, and a sandbox left up goes with Land or the worktree: neither is the work
