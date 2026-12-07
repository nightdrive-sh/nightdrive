#!/usr/bin/env python3
"""A task's Claude session run inside Tasks, without a terminal (#3869; Jari 29.11.: turn by turn, as Ask
Claude). Each turn is `claude -p --output-format stream-json`, the first with --session-id and the rest with --resume,
its prompt given on stdin, in a transient systemd user unit (turn.py), so it goes on when the window or Quickshell closes. Without a user manager
(the sandbox) the turn runs under setsid instead.

Per session, in Tasks' state folder (runs/):
- SID.json     how to run it: the task's number and name, its folder, do, plan or ask, and the environment to pass on
- SID.jsonl    Claude's stream-json events, with Nightdrive's own line before each turn ({"type": "nightdrive_turn"})
               and after it ({"type": "nightdrive_end", "status": done|error|cancelled})
- SID.pid      turn.py's pid while a turn runs
- SID.hold     {pid, tasks} while no turn runs but Claude is kept for the commands it left in the background (#4009):
               the next message goes to it (launch), and the page shows what still runs
- SID.queue    what was written, one JSON string a line, until turn.py takes it: at once while a turn runs here
               (#4308, Claude reads it in at its next step), else as the next turn's prompt
- SID.live     while a turn runs here and takes what is written at once (turn.feed): say() tells "sent", not "queued"
- SID.sent     what was given to the running turn and Claude hasn't read in yet (sent.py): shown as sent
- SID.added.jsonl  the tasks the session added (added.py, #4481): its thread shows them as a card, not a notification
- SID.ask.json what Claude wants to run and its auto mode would ask about (permit.py), until the window answers
               in SID.answer.json (answer())
- SID.remote, SID.mirror.json, SID.transcript.jsonl  a run on another computer (remote.py, #4203): its folder
               there, the mirror's place in its files, and its transcript as mirrored. The files above are then
               copies of the host's, kept by mirror.py over ssh, and SID.pid holds the mirror's pid while a turn runs
- SID.settings.json  how the session was started (its folder, model, effort, opener, config: its Claude account's
               folder, account.py; asked: only Ask so far), so a later turn, Continue or a terminal
               goes on alike (#3868): Claude Code finds a conversation only from the folder it was started in
The conversation itself is read from Claude Code's transcript, as before (work.thread).
"""

import fcntl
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
CUT = 6000                # transcript.LONG: the characters of a message the thread shows
# What a turn needs of the caller's environment: a systemd unit starts with the user manager's, not the window's
PASS = ("NIGHTDRIVE_TASKS_DIR", "NIGHTDRIVE_TASKS_CONFIG", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "NIGHTDRIVE_TASKS_NO_SIGNALS", "NIGHTDRIVE_CLAUDE",
        "PATH", "CLAUDE_CONFIG_DIR", "NIGHTDRIVE_TASKS_PERMISSION_MODE", "NIGHTDRIVE_TASKS_QUEUE_ONLY")


def files(sid):
    return {k: RUNS / f"{sid}{s}" for k, s in (("spec", ".json"), ("events", ".jsonl"), ("pid", ".pid"),
                                             ("queue", ".queue"), ("ask", ".ask.json"), ("answer", ".answer.json"),
                                             ("settings", ".settings.json"), ("extras", ".extras"), ("hold", ".hold"),
                                             ("sent", ".sent"), ("live", ".live"), ("added", ".added.jsonl"))}


def unit(sid):
    return f"nightdrive-task-{sid[:8]}"


def systemd_here():
    run = os.environ.get("XDG_RUNTIME_DIR") or ""
    return bool(run) and os.path.exists(os.path.join(run, "systemd/private")) and shutil.which("systemd-run")


def pid_of(sid):
    try:
        pid = int(files(sid)["pid"].read_text().strip())
    except (OSError, ValueError):
        return 0
    try:
        os.kill(pid, 0)
        return pid
    except OSError:
        # A run on another computer whose mirror ended mid-turn (this computer restarted): a new one picks it up
        if files(sid)["pid"].with_suffix(".remote").exists():
            import remote
            remote.revive(sid)
        return 0


def running(sid):
    return pid_of(sid) > 0


def held(sid):
    """{pid, tasks} of a turn.py that holds Claude for its background commands between turns (#4009), else None"""
    try:
        h = json.loads(files(sid)["hold"].read_text(encoding="utf-8"))
        os.kill(int(h["pid"]), 0)
        return h
    except (OSError, ValueError, KeyError, TypeError):
        return None


def background(sid):
    """What a held session still runs in the background: [description], [] when none"""
    h = held(sid) or {}
    return [str(t.get("description") or t.get("task_id") or "") for t in h.get("tasks") or [] if isinstance(t, dict)]


def settings(sid):
    """{dir, model, effort, opener} the session was started with, as far as given; {} for one Tasks hasn't started"""
    try:
        return json.loads(files(sid)["settings"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember(sid, **given):
    """Keeps what is given (empty values leave the kept ones) and returns them all"""
    kept = {**settings(sid), **{k: v for k, v in given.items() if v}}
    RUNS.mkdir(parents=True, exist_ok=True)
    store.write(files(sid)["settings"], json.dumps(kept, ensure_ascii=False) + "\n")
    return kept


def forget(sid, *keys):
    """Takes the keys out of what the session was started with (remember keeps a value once given)"""
    kept = settings(sid)
    if any(k in kept for k in keys):
        store.write(files(sid)["settings"], json.dumps({k: v for k, v in kept.items() if k not in keys},
                                                       ensure_ascii=False) + "\n")


def launch(sid, number, name, folder, mode, prompt, model="", effort="", opener="", project="", system="", config=None, env=None, mcp=None):
    """A turn of session sid: a new conversation the first time, resumed after. mode: do, plan or ask (ask.py: it
    reads, and what would change something is asked). model and effort
    as claude takes them ("": Claude Code's own); opener, the session that started it, for the sessions bar;
    project: the list whose project manager it is (pm.py), with number 0; system: added to Claude Code's system
    prompt on every turn (the PM's rules, so they aren't a message in its conversation); config: the Claude account's
    CLAUDE_CONFIG_DIR (account.env_value: "" for the default), None for the caller's; env: more for its environment
    (connectors.env: the claude.ai connectors or not); mcp: the MCP servers it gets, {name: config}, or None for
    Claude Code's own (mcp_servers.servers)"""
    if running(sid):
        raise ValueError(f"#{number} has a turn running: what you write waits for it, or Stop ends it.")
    RUNS.mkdir(parents=True, exist_ok=True)
    f = files(sid)
    spec = {"sid": sid, "number": number, "name": name, "dir": folder, "mode": mode, "prompt": prompt,
            "model": model, "effort": effort, "opener": opener, "project": project, "system": system, "mcp": mcp,
            "claude": str(CLAUDE), "env": {k: os.environ[k] for k in PASS if k in os.environ}}
    if config is not None:
        spec["env"].pop("CLAUDE_CONFIG_DIR", None)
        if config:
            spec["env"]["CLAUDE_CONFIG_DIR"] = config
    spec["env"].update(env or {})
    store.write(f["spec"], json.dumps(spec, ensure_ascii=False, indent=1) + "\n")
    import remote   # here: remote imports this file
    if remote.parse(folder):
        return remote.launch(sid, spec)     # on another computer, its files mirrored here (#4203)
    # Claude still runs, kept for a command it left in the background: only it can take the turn, so turn.py takes
    # it from the queue (its mode and model from the spec just written)
    if held(sid):
        say(sid, prompt)
        for _ in range(30):
            if running(sid) or not held(sid):
                return
            time.sleep(0.05)
        return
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
    """Written while a turn runs: "sent" when the turn takes it at once (turn.py gives it to Claude, who reads it in at
    its next step, #4308), "queued" when it waits for the next turn (a turn ending, a Stop)"""
    RUNS.mkdir(parents=True, exist_ok=True)
    path = files(sid)["queue"]
    _queue(path, text)
    return "sent" if taking(sid) else "queued"


def taking(sid):
    """Whether a turn running here takes what is written at once: its SID.live, written by the turn.py that runs"""
    try:
        return running(sid) and int(files(sid)["live"].read_text().strip()) == pid_of(sid)
    except (OSError, ValueError):
        return False


def _queue(path, text):
    while True:
        with open(path, "a", encoding="utf-8") as q:
            # Locked as replace_queued and turn.take_queue lock it; a file taken meanwhile (renamed away) is the
            # turn's, already read or being read: written to the new queue instead
            fcntl.flock(q, fcntl.LOCK_EX)
            if not _is_file(path, q):
                continue
            q.write(json.dumps(text, ensure_ascii=False) + "\n")
            return


def _is_file(path, f):
    """Whether the open file f is still the one at path (turn.take_queue renames the queue away to take it)"""
    try:
        return os.stat(path).st_ino == os.fstat(f.fileno()).st_ino
    except OSError:
        return False


def replace_queued(sid, old, new):
    """Your message still waiting in the queue, changed in its place (#4052: ↑ in an empty field edits it): the last
    one that is old (or begins with it: the thread shows a long one cut, transcript.LONG) becomes new, or goes when
    new is empty. False when it isn't there any more: the turn took it, or it was never queued. A PM's line of what
    the user did (pm_news, #4370) before it isn't what the thread shows: matched without it, and kept before the new
    one, or given back to be told on the next turn when the message goes"""
    import pm_news
    old = (old or "").strip()
    path = files(sid)["queue"]
    try:
        f = open(path, "r+", encoding="utf-8")
    except OSError:
        return False
    with f:
        fcntl.flock(f, fcntl.LOCK_EX)
        if not old or not _is_file(path, f):
            return False
        lines = f.read().splitlines()
        texts, heads = [], []
        for line in lines:
            try:
                t = json.loads(line)
            except ValueError:
                t = None
            head, t = pm_news.split(t) if isinstance(t, str) else ("", None)
            texts.append(t.strip() if isinstance(t, str) else None)
            heads.append(head)
        at = next((i for i in reversed(range(len(texts))) if texts[i] == old), None)
        if at is None:
            at = next((i for i in reversed(range(len(texts))) if len(old) >= CUT and (texts[i] or "").startswith(old)), None)
        if at is None:
            return False
        if (new or "").strip():
            lines[at] = json.dumps(f"{heads[at]}\n\n{new.strip()}" if heads[at] else new.strip(), ensure_ascii=False)
        else:
            del lines[at]
            if heads[at]:
                pm_news.give_back_of(sid, heads[at])
        f.seek(0)
        f.truncate()
        f.write("".join(line + "\n" for line in lines if line.strip()))
    return True


def take_left(sid):
    """What waits in the queue with no turn to take it (a Stop, a turn that failed to start): one prompt, as turn.py
    joins them, the queue emptied; "" when none. Only when no turn runs (it takes its own)"""
    if running(sid):
        return ""
    from turn import take_queue     # here: turn.py is run as a script, and reads its RUNS from the environment
    return take_queue(files(sid)["queue"])


def stop(sid):
    import remote
    if remote.folder_of(sid):
        return remote.stop(sid)
    if systemd_here():
        subprocess.run(["systemctl", "--user", "stop", unit(sid)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        return
    pid = pid_of(sid) or int((held(sid) or {}).get("pid") or 0)
    if pid:
        os.kill(pid, signal.SIGTERM)


def asking(sid):
    """What Claude waits to be allowed: {id, tool, input, at}, or None. Only while its turn runs: a stopped one's
    question is no longer anyone's"""
    try:
        ask = json.loads(files(sid)["ask"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return ask if running(sid) and waited_for(sid, ask) else None


ASK_LIFE = 3600 * 1000      # ms: permit.WAIT, for a card written before it said its own end


def waited_for(sid, ask):
    """Whether permit.py still waits for the answer (#4243): a card whose server was killed, or whose time is up,
    left Allow spinning for hours. The pid is looked at only here: a run on another computer has its own"""
    until = ask.get("until") or (ask.get("at") or 0) + ASK_LIFE      # one written before until was
    if ask.get("at") and time.time() * 1000 > until:
        return False
    pid = ask.get("pid")
    if not pid or files(sid)["pid"].with_suffix(".remote").exists():
        return True
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False


def questions(ask):
    """The questions of an AskUserQuestion, in order; [] for anything else Claude asks to run"""
    if (ask or {}).get("tool") != "AskUserQuestion":
        return []
    return [q.get("question", "") for q in (ask.get("input") or {}).get("questions") or []]


def answer(sid, allow, chosen=(), said=""):
    """Allow or Deny what the turn waits for; chosen: an AskUserQuestion's answers, one per question in order (a
    label, or the user's own words), which allow it. said: the user's words in place of the choices (a card of
    several questions answered from the message field, #3929), which go with deny: Claude reads them (permit.py)"""
    ask = asking(sid)
    if not ask:
        raise ValueError("Claude isn't asking anything now.")
    asked = questions(ask)
    if chosen and not allow:
        raise ValueError("Answers go with allow.")
    if said and (allow or chosen):
        raise ValueError("Your own words go with deny, in place of the answers.")
    if chosen and len(chosen) != len(asked):
        raise ValueError(f"Claude asks {len(asked)} question(s): give one answer each." if asked
                         else "Claude isn't asking a question with choices.")
    if asked and allow and not chosen:
        raise ValueError("Claude asks a question: give the answer (--answer), or deny it.")
    path = files(sid)["answer"]
    tmp = path.with_suffix(".tmp")
    out = {"id": ask["id"], "answer": "allow" if allow else "deny"}
    if chosen:
        out["answers"] = dict(zip(asked, chosen))
    if said:
        out["said"] = said
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return ask


# A turn's own events run to megabytes (98 runs held 237 MB, 29 000 lines): parsing them all for the last end took
# 0.7 s of CPU, every 2 s while Tasks showed (#3989). The end is a line of ours, written last, so it is looked for
# from the file's end backwards, a block at a time, and only lines that name it are parsed.
END_MARK = b'"nightdrive_end"'
BLOCK = 65536


def last_end(sid):
    """The last turn's nightdrive_end event, {} before one ended"""
    try:
        f = open(files(sid)["events"], "rb")
    except OSError:
        return {}
    with f:
        pos = f.seek(0, os.SEEK_END)
        head = b""                      # a line cut by the block before, finished by the next block back
        while pos > 0:
            step = min(BLOCK, pos)
            pos -= step
            f.seek(pos)
            lines = (f.read(step) + head).split(b"\n")
            head = lines.pop(0) if pos > 0 else b""
            for line in reversed(lines):
                if END_MARK not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("type") == "nightdrive_end":
                    return e
    return {}


def ended_since(sid, at):
    e = last_end(sid)                   # ends are written in order: the last is the latest
    return bool(e) and e.get("at", 0) >= at


def started(sid):
    """When the running turn began (ms; its pid file is written as it starts), 0 when none runs: Running's duration"""
    if not running(sid):
        return 0
    try:
        return int(files(sid)["pid"].stat().st_mtime * 1000)
    except OSError:
        return 0


def state(sid):
    """{running, queued, status (the last turn's: done, error, cancelled, "" before one ended), message, at, started
    (the running turn's start, ms), background (what a session between turns still runs, held())}"""
    last = last_end(sid)
    try:
        queued = sum(1 for l in files(sid)["queue"].read_text(encoding="utf-8").splitlines() if l.strip())
    except OSError:
        queued = 0
    if queued and taking(sid):
        queued = 0          # the running turn takes it within a moment (#4308): sent, not waiting
    return {"running": running(sid), "queued": queued, "status": last.get("status", ""),
            "message": last.get("message", ""), "at": last.get("at", 0), "ask": asking(sid),
            "started": started(sid), "background": background(sid)}


def every():
    """Each session that has run inside Tasks: {sid: state}"""
    if not RUNS.is_dir():
        return {}
    return {p.stem: state(p.stem) for p in RUNS.glob("*.json") if "." not in p.stem}   # SID.json, not SID.ask.json
