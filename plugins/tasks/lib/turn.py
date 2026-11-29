#!/usr/bin/env python3
"""A task's turns, inside the transient unit runs.py starts (or under setsid): `turn.py SID`. Runs Claude Code for
the spec's prompt, appends its stream-json events to SID.jsonl between Nightdrive's own start and end lines, then takes
what was written meanwhile (SID.queue) as the next turn, until nothing waits. A stop (systemctl stop, or SIGTERM)
ends Claude and says so in the events.

Kept to the standard library and away from Tasks' store: a unit starts with the user manager's environment, so the
caller's (its tasks folder, a test's) comes in the spec, for Claude and the tools it runs.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
ERR_CHARS = 300          # of Claude's stderr in a failed turn's message


def now_ms():
    return int(time.time() * 1000)


def append(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def take_queue(path):
    """What waits, as one prompt (several messages, a blank line between), and the file emptied; "" when none"""
    taking = path.with_suffix(".taking")
    try:
        os.replace(path, taking)       # atomic: a message written now goes into a new queue file
    except OSError:
        return ""
    try:
        texts = [json.loads(l) for l in taking.read_text(encoding="utf-8").splitlines() if l.strip()]
    finally:
        taking.unlink(missing_ok=True)
    return "\n\n".join(t for t in texts if isinstance(t, str) and t.strip())


def argv(spec, prompt, resume):
    a = [spec["claude"], "-p", "--output-format", "stream-json", "--verbose"]
    a += ["--resume", spec["sid"]] if resume else ["--session-id", spec["sid"], "-n", spec["name"]]
    # Auto as the user's terminal sessions, or plan for Create plan (Claude looks and asks before it changes
    # anything). What auto would still ask is denied for now; Allow and Deny on the task's page come next (#3869)
    a += ["--permission-mode", "plan" if spec["mode"] == "plan" else "auto", "--permission-prompts", "none"]
    return a + ["--", prompt]


def child_env(spec):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}   # not a child of another session
    env.update(spec.get("env") or {})
    env["NIGHTDRIVE_TASK"] = str(spec["number"])
    return env


def main(sid):
    spec_path, ev, pid_path, queue = (RUNS / f"{sid}{s}" for s in (".json", ".jsonl", ".pid", ".queue"))
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    pid_path.write_text(f"{os.getpid()}\n")
    child = None
    stopped = False

    def on_term(signum, frame):
        nonlocal stopped
        stopped = True
        if child and child.poll() is None:
            child.terminate()
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    # Resumed when Claude Code has the conversation already (a turn ran, here or in a terminal)
    resume = any(any(Path(d).glob(f"projects/*/{sid}.jsonl")) for d in config_dirs(spec))
    prompt = spec["prompt"]
    try:
        while prompt and not stopped:
            append(ev, {"type": "nightdrive_turn", "prompt": prompt, "mode": spec["mode"], "at": now_ms()})
            with open(ev, "a", encoding="utf-8") as out:
                child = subprocess.Popen(argv(spec, prompt, resume), cwd=spec["dir"], env=child_env(spec),
                                         stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, text=True)
                _, err = child.communicate()
            resume = True
            if stopped:
                status, message = "cancelled", "Stopped"
            elif child.returncode:
                status = "error"
                message = (err or "").strip().splitlines()[-1][:ERR_CHARS] if (err or "").strip() else f"Claude stopped ({child.returncode})"
            else:
                status, message = "done", ""
            append(ev, {"type": "nightdrive_end", "status": status, "message": message, "at": now_ms()})
            prompt = "" if stopped else take_queue(queue)
    finally:
        pid_path.unlink(missing_ok=True)


def config_dirs(spec):
    """Claude Code's folder for this session's account (work.config_dirs has them all)"""
    conf = (spec.get("env") or {}).get("CLAUDE_CONFIG_DIR")
    return [conf] if conf else [str(Path.home() / ".claude")]


if __name__ == "__main__":
    main(sys.argv[1])
