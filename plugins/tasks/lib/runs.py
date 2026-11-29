#!/usr/bin/env python3
"""A task's Claude session run inside Tasks, without a terminal (TasksNew, #3869; Jari 29.11.: turn by turn, as Ask
Claude). Each turn is `claude -p --output-format stream-json`, the first with --session-id and the rest with --resume,
in a transient systemd user unit (turn.py), so it goes on when the window or Quickshell closes. Without a user manager
(the sandbox) the turn runs under setsid instead.

Per session, in Tasks' state folder (runs/):
- SID.json     how to run it: the task's number and name, its folder, plan or do, and the environment to pass on
- SID.jsonl    Claude's stream-json events, with Nightdrive's own line before each turn ({"type": "nightdrive_turn"})
               and after it ({"type": "nightdrive_end", "status": done|error|cancelled})
- SID.pid      turn.py's pid while a turn runs
- SID.queue    what was written while a turn ran, one JSON string a line: the next turn's prompt
- SID.ask.json what Claude wants to run and its auto mode would ask about (permit.py), until the window answers
               in SID.answer.json (answer())
The conversation itself is read from Claude Code's transcript, as before (work.thread).
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import store

HERE = Path(__file__).resolve().parent
TURN = HERE / "turn.py"
RUNS = store.STATE / "runs"
# Claude Code; a test puts a fake one here
CLAUDE = Path(os.environ.get("NIGHTDRIVE_CLAUDE") or Path.home() / ".local/bin/claude")
# What a turn needs of the caller's environment: a systemd unit starts with the user manager's, not the window's
PASS = ("NIGHTDRIVE_TASKS_DIR", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "NIGHTDRIVE_TASKS_NO_SIGNALS", "NIGHTDRIVE_CLAUDE",
        "PATH", "CLAUDE_CONFIG_DIR", "NIGHTDRIVE_TASKS_PERMISSION_MODE")


def files(sid):
    return {k: RUNS / f"{sid}{s}" for k, s in (("spec", ".json"), ("events", ".jsonl"), ("pid", ".pid"),
                                             ("queue", ".queue"), ("ask", ".ask.json"), ("answer", ".answer.json"))}


def unit(sid):
    return f"nightdrive-task-{sid[:8]}"


def systemd_here():
    run = os.environ.get("XDG_RUNTIME_DIR") or ""
    return bool(run) and os.path.exists(os.path.join(run, "systemd/private")) and shutil.which("systemd-run")


def pid_of(sid):
    try:
        pid = int(files(sid)["pid"].read_text().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return 0


def running(sid):
    return pid_of(sid) > 0


def launch(sid, number, name, folder, mode, prompt):
    """A turn of session sid: a new conversation the first time, resumed after. mode: do or plan"""
    if running(sid):
        raise ValueError(f"#{number} has a turn running: what you write waits for it, or Stop ends it.")
    RUNS.mkdir(parents=True, exist_ok=True)
    f = files(sid)
    spec = {"sid": sid, "number": number, "name": name, "dir": folder, "mode": mode, "prompt": prompt,
            "claude": str(CLAUDE), "env": {k: os.environ[k] for k in PASS if k in os.environ}}
    store.write(f["spec"], json.dumps(spec, ensure_ascii=False, indent=1) + "\n")
    argv = [sys.executable, str(TURN), sid]
    env = {**os.environ, "NIGHTDRIVE_RUNS": str(RUNS)}
    if systemd_here():
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit(sid)}",
                        f"--setenv=NIGHTDRIVE_RUNS={RUNS}", "--property=KillMode=mixed", *argv],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=20)
    else:
        subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    # The pid file says it runs: wait for it a moment, so the window's next read shows the turn
    for _ in range(30):
        if running(sid) or ended_since(sid, 0):
            break
        time.sleep(0.05)


def say(sid, text):
    """Written while a turn runs: kept for the next turn (turn.py takes it when this one ends)"""
    RUNS.mkdir(parents=True, exist_ok=True)
    with open(files(sid)["queue"], "a", encoding="utf-8") as q:
        q.write(json.dumps(text, ensure_ascii=False) + "\n")


def stop(sid):
    if systemd_here():
        subprocess.run(["systemctl", "--user", "stop", unit(sid)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        return
    pid = pid_of(sid)
    if pid:
        os.kill(pid, signal.SIGTERM)


def asking(sid):
    """What Claude waits to be allowed: {id, tool, input, at}, or None. Only while its turn runs: a stopped one's
    question is no longer anyone's"""
    try:
        ask = json.loads(files(sid)["ask"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return ask if running(sid) else None


def answer(sid, allow):
    ask = asking(sid)
    if not ask:
        raise ValueError("Claude isn't asking anything now.")
    path = files(sid)["answer"]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"id": ask["id"], "answer": "allow" if allow else "deny"}), encoding="utf-8")
    os.replace(tmp, path)
    return ask


def events(sid):
    try:
        lines = files(sid)["events"].read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def ended_since(sid, at):
    return any(e.get("type") == "nightdrive_end" and e.get("at", 0) >= at for e in events(sid))


def state(sid):
    """{running, queued, status (the last turn's: done, error, cancelled, "" before one ended), message, at}"""
    ends = [e for e in events(sid) if e.get("type") == "nightdrive_end"]
    last = ends[-1] if ends else {}
    try:
        queued = sum(1 for l in files(sid)["queue"].read_text(encoding="utf-8").splitlines() if l.strip())
    except OSError:
        queued = 0
    return {"running": running(sid), "queued": queued, "status": last.get("status", ""),
            "message": last.get("message", ""), "at": last.get("at", 0), "ask": asking(sid)}


def every():
    """Each session that has run inside Tasks: {sid: state}"""
    if not RUNS.is_dir():
        return {}
    return {p.stem: state(p.stem) for p in RUNS.glob("*.json") if "." not in p.stem}   # SID.json, not SID.ask.json
