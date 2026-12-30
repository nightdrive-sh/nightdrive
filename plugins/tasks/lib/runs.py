#!/usr/bin/env python3
"""A task's Claude session run inside Tasks, without a terminal (#3869; Jari 29.11.: turn by turn, as Ask
Claude). Each turn is `claude -p --output-format stream-json`, the first with --session-id and the rest with --resume,
its prompt given on stdin, in a transient systemd user unit (turn.py), so it goes on when the window or Quickshell closes. Without a user manager
(the sandbox) the turn runs under setsid instead.

Per session, in Tasks' state folder (runs/):
- SID.json     how to run it: the task's number and name, its folder, do, plan or ask, and the environment to pass on
- SID.jsonl    Claude's stream-json events, with Nightdrive's own line before each turn ({"type": "nightdrive_turn"})
               and after it ({"type": "nightdrive_end", "status": done|error|cancelled})
- SID.pid      turn.py's pid while a turn runs; counted only while that pid is turn.py for this session (pid_check)
- SID.hold     {pid, tasks} while no turn runs but Claude is kept for the commands it left in the background (#4009):
               the next message goes to it (launch), and the page shows what still runs
- SID.works    what Claude runs in the background while a turn runs here (background_work.py, #6345)
- SID.queue    what was written, one JSON string a line, until turn.py takes it: at once while a turn runs here
               (#4308, Claude reads it in at its next step), else as the next turn's prompt (message_queue.py)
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
- SID.mcp.json the MCP servers Claude was started with, while turn.py runs: a file, as their tokens don't belong on
               a command line (#4707)
The conversation itself is read from Claude Code's transcript, as before (work.thread). The folder is 0700 and its
files 0600 (private.py); SID.jsonl keeps its last turns only, and an orphan's files go (prune.py, #4707).
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import background as own_unit
import background_work
import message_queue
import pid_check
import private
import run_ends
import sent
import store

HERE = Path(__file__).resolve().parent
TURN = HERE / "turn.py"
RUNS = store.STATE / "runs"
# Claude Code; a test puts a fake one here
CLAUDE = Path(os.environ.get("NIGHTDRIVE_CLAUDE") or Path.home() / ".local/bin/claude")
CUT = 6000                # transcript.LONG: the characters of a message the thread shows
# What a turn needs of the caller's environment: a systemd unit starts with the user manager's, not the window's
PASS = ("NIGHTDRIVE_TASKS_DIR", "NIGHTDRIVE_TASKS_CONFIG", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "NIGHTDRIVE_TASKS_NO_SIGNALS", "NIGHTDRIVE_CLAUDE",
        "PATH", "CLAUDE_CONFIG_DIR", "NIGHTDRIVE_TASKS_PERMISSION_MODE", "NIGHTDRIVE_TASKS_QUEUE_ONLY",
        "NIGHTDRIVE_TASKS_KEEP_EVENTS")


def ensure():
    """The runs folder, 0700: what is in it is the user's alone (#4707), a folder made before narrowed too"""
    return private.folder(RUNS)


def files(sid):
    return {k: RUNS / f"{sid}{s}" for k, s in (("spec", ".json"), ("events", ".jsonl"), ("pid", ".pid"),
                                             ("queue", ".queue"), ("ask", ".ask.json"), ("answer", ".answer.json"),
                                             ("settings", ".settings.json"), ("extras", ".extras"), ("hold", ".hold"),
                                             ("sent", ".sent"), ("live", ".live"), ("works", ".works"), ("added", ".added.jsonl"),
                                             ("allowed", ".allowed.json"))}


def unit(sid):
    return f"nightdrive-task-{sid[:8]}"


def systemd_here():
    run = os.environ.get("XDG_RUNTIME_DIR") or ""
    return bool(run) and os.path.exists(os.path.join(run, "systemd/private")) and shutil.which("systemd-run")


def remote_run(sid):
    return files(sid)["pid"].with_suffix(".remote").exists()


def pid_of(sid):
    """turn.py's pid (a run on another computer: its mirror's) while a turn runs, else 0. Only a process that is that
    script for this session counts (pid_check, #4704): a file left by a power cut may name anyone's by now"""
    path = files(sid)["pid"]
    if not path.exists():
        return 0
    remote = remote_run(sid)
    # A run on another computer keeps its file: it tells revive that its mirror ended mid-turn
    pid = pid_check.pid(path, sid, clean=not remote)
    if not pid and remote and path.exists():
        # Its mirror ended mid-turn (this computer restarted): a new one picks it up
        import remote as remote_mod
        remote_mod.revive(sid)
    return pid


def running(sid):
    return pid_of(sid) > 0


def held(sid):
    """{pid, tasks} of a turn.py that holds Claude for its background commands between turns (#4009), else None"""
    return pid_check.read(files(sid)["hold"], sid, clean=not remote_run(sid))


def background(sid):
    """What the session runs in the background, between turns or during one: background_work.shown's, [] when none"""
    h = held(sid)
    return background_work.shown(h.get("tasks") if h else background_work.read(files(sid)["works"]) if running(sid) else [])


def settings(sid):
    """{dir, model, effort, opener} the session was started with, as far as given; {} for one Tasks hasn't started"""
    try:
        return json.loads(files(sid)["settings"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def remember(sid, **given):
    """Keeps what is given (empty values leave the kept ones) and returns them all"""
    kept = {**settings(sid), **{k: v for k, v in given.items() if v}}
    ensure()
    private.write(files(sid)["settings"], json.dumps(kept, ensure_ascii=False) + "\n")
    return kept


def forget(sid, *keys):
    """Takes the keys out of what the session was started with (remember keeps a value once given)"""
    kept = settings(sid)
    if any(k in kept for k in keys):
        private.write(files(sid)["settings"], json.dumps({k: v for k, v in kept.items() if k not in keys},
                                                       ensure_ascii=False) + "\n")


def launch(sid, number, name, folder, mode, prompt, model="", effort="", opener="", project="", system="", config=None, env=None, mcp=None, deny=None, sandbox=False, only=None, unruled=False, allow=None):
    """A turn of session sid: a new conversation the first time, resumed after. mode: do, plan or ask (ask.py: it
    reads, and what would change something is asked). model and effort
    as claude takes them ("": Claude Code's own); opener, the session that started it, for the sessions bar;
    project: the list whose project manager it is (pm.py), with number 0; system: added to Claude Code's system
    prompt on every turn (the PM's rules, so they aren't a message in its conversation); config: the Claude account's
    CLAUDE_CONFIG_DIR (account.env_value: "" for the default), None for the caller's; env: more for its environment
    (connectors.env: the claude.ai connectors or not); mcp: the MCP servers it gets, {name: config}, or None for
    Claude Code's own (mcp_servers.servers); deny: permission rules it may not run, auto mode or not (chat.py).
    sandbox: its commands in Claude Code's sandbox, held to its folder (chat.py, turn.SANDBOX); allow: rules it runs
    unasked there (#5529). only: nothing
    but these of Nightdrive's tools, and its questions (only_tools.py). unruled: without the rules the conversation
    was begun with (system_prompt.py).
    Returns "turn", or "sent" or "queued" (say) when a turn had begun meanwhile and the prompt went to it. One that
    can't start is a ValueError that says why, the spec as it was: a new one reads as a turn starting (one_run.alive),
    and a Retry then went to the queue of a turn that never came (#4703)"""
    if running(sid):
        raise ValueError(f"#{number} has a turn running: what you write waits for it, or Stop ends it.")
    ensure()
    f = files(sid)
    spec = {"sid": sid, "number": number, "name": name, "dir": folder, "mode": mode, "prompt": prompt,
            "model": model, "effort": effort, "opener": opener, "project": project, "system": system, "mcp": mcp,
            "deny": list(deny or []), "sandbox": bool(sandbox), "only": list(only or []), "unruled": bool(unruled),
            "allow": list(allow or []) if sandbox else [],
            "claude": str(CLAUDE), "env": {k: os.environ[k] for k in PASS if k in os.environ}}
    # The window's own may lack ~/.local/bin, and Claude then didn't find `nightdrive` (#5984)
    spec["env"]["PATH"] = own_unit.path()
    if config is not None:
        spec["env"].pop("CLAUDE_CONFIG_DIR", None)
        if config:
            spec["env"]["CLAUDE_CONFIG_DIR"] = config
    spec["env"].update(env or {})
    was = _spec_now(f["spec"])
    private.write(f["spec"], json.dumps(spec, ensure_ascii=False, indent=1) + "\n")
    try:
        how = _launch(sid, spec)
    except BaseException as e:
        # One that may have begun on another computer keeps its spec: its mirror shows the turn once the host answers
        if not running(sid) and not getattr(e, "unclear", False):
            _spec_back(f["spec"], was)
        raise
    import prune    # here: prune imports this file
    try:
        prune.maybe()   # once a day, the old runs' files (#4707)
    except OSError:
        pass            # the turn has begun: a prune is for another day
    return how


def _spec_now(path):
    try:
        return path.read_text(encoding="utf-8"), path.stat()
    except OSError:
        return None


def _spec_back(path, was):
    if was is None:
        path.unlink(missing_ok=True)
        return
    private.write(path, was[0])
    os.utime(path, ns=(was[1].st_atime_ns, was[1].st_mtime_ns))


def _launch(sid, spec):
    import remote   # here: remote imports this file
    if remote.parse(spec["dir"]):
        remote.launch(sid, spec)            # on another computer, its files mirrored here (#4203)
        return "turn"
    # Claude still runs, kept for a command it left in the background: only it can take the turn, so turn.py takes
    # it from the queue (its mode and model from the spec just written). One that wants what it can't be told (another
    # account, effort, Ask's read-only tools: turn.started_as) is ended first, with its commands, and a new one takes it
    if held(sid) and not let_go_for(sid, spec):
        say(sid, spec["prompt"])
        for _ in range(30):
            if running(sid) or not held(sid):
                break
            time.sleep(0.05)
        return "turn"
    at = int(time.time() * 1000)
    argv = [sys.executable, str(TURN), sid]
    env = {**os.environ, "NIGHTDRIVE_RUNS": str(RUNS)}
    if systemd_here():
        if not _start_unit(sid, argv):
            return say(sid, spec["prompt"])
    else:
        subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    # The pid file says it runs: wait for it a moment, so the window's next read shows the turn
    for _ in range(30):
        if running(sid) or ended_since(sid, at):
            break
        time.sleep(0.05)
    return "turn"


UNIT_WAIT = 3       # s: for the last turn's unit to end, when its name is still taken
STOP_WAIT = 10      # s: for a held Claude to end once stopped


def let_go_for(sid, spec):
    """Whether the held Claude was ended so the spec's turn starts a new one (#4708): it started as the spec doesn't
    want (the account switched at a limit, another effort), so the reply's account would have been a word only. An Ask
    turn doesn't end the user's server for a question: refused, Stop first. A hold file from before this tells nothing:
    handed over as before"""
    from turn import started_as     # here: turn.py is the unit's script, not imported to launch
    was = (held(sid) or {}).get("started")
    if was is None or was == started_as(spec):
        return False
    if spec.get("mode") == "ask":
        raise ValueError(f"#{spec.get('number')}'s Claude still runs {', '.join(w['text'] for w in background(sid)) or 'a command'} in "
                         "the background, which a question can't use read-only: Stop it first, or ask once it ends.")
    if not let_go(sid) and running(sid):
        # Its command ended meanwhile and Claude began a turn of its own about it: as it was started, still
        raise ValueError(f"#{spec.get('number')}'s Claude began a turn of its own as its command ended: write again "
                         "once it ends, or Stop it.")
    return True


def let_go(sid, wait=STOP_WAIT):
    """The held Claude stopped with what it runs in the background, and waited for until it has gone; False when none
    was held. ValueError when it outlives wait (a new turn beside it would be a second Claude in the conversation)"""
    if not held(sid) or running(sid):
        return False
    stop(sid)
    end = time.monotonic() + wait
    while held(sid) or running(sid):
        if time.monotonic() > end:
            raise ValueError(f"Claude kept for its background commands didn't end in {wait} s: Stop it, and try again.")
        time.sleep(0.05)
    return True


def _start_unit(sid, argv):
    """turn.py in the session's unit; False when the unit's last turn.py, about to end, took what waited as a new turn:
    the session runs, with another prompt. A unit still ending holds its name for a moment after the pid file has
    gone, and a message written then would fail to start: tried again until it has ended"""
    end = time.monotonic() + UNIT_WAIT
    while True:
        try:
            p = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit(sid)}",
                                f"--setenv=NIGHTDRIVE_RUNS={RUNS}", "--property=KillMode=mixed", *argv],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                               timeout=20)
        except subprocess.TimeoutExpired:
            if running(sid):
                return True
            raise ValueError("Claude couldn't start: systemd didn't answer in 20 s. Try again.") from None
        except OSError as e:
            raise ValueError(f"Claude couldn't start: systemd-run: {e.strerror or e}") from None
        if p.returncode == 0:
            return True
        if running(sid):
            return False
        said = (p.stderr.strip().splitlines() or [f"systemd-run ended with {p.returncode}"])[-1]
        taken = "already" in said       # "Unit … was already loaded or has a fragment file."
        if not taken or time.monotonic() > end:
            raise ValueError("Claude couldn't start: " + ("its last turn is still ending. Try again in a moment."
                                                          if taken else said))
        time.sleep(0.2)


def say(sid, text):
    """Written while a turn runs: "sent" when the turn takes it at once (turn.py gives it to Claude, who reads it in at
    its next step, #4308), "queued" when it waits for the next turn (a turn ending, a Stop)"""
    ensure()
    message_queue.add(files(sid)["queue"], text)
    return "sent" if taking(sid) else "queued"


def went(out):
    """{queued, sent} of a start's answer: both false for a turn of its own, else how the turn another had started a
    moment before got it (delivered)"""
    return {k: out.get("delivered") == k for k in ("queued", "sent")}


def taking(sid):
    """Whether a turn running here takes what is written at once: its SID.live, written by the turn.py that runs"""
    try:
        return running(sid) and int(files(sid)["live"].read_text().strip()) == pid_of(sid)
    except (OSError, ValueError):
        return False


def replace_queued(sid, old, new):
    """Your message still waiting in the queue, changed in its place (#4052: ↑ in an empty field edits it): the last
    one that is old (or shows as it: the thread has a long one cut, transcript.cut) becomes new, or goes when
    new is empty. False when it isn't there any more: the turn took it, or it was never queued. A PM's line of what
    the user did (pm_news, #4370) before it isn't what the thread shows: matched without it, and kept before the new
    one, or given back to be told on the next turn when the message goes"""
    import pm_news
    import work     # here: it imports this file
    cut = work.reader().cut
    old, new = (old or "").strip(), (new or "").strip()
    gone, done = [], []

    def edit(was):
        split = [pm_news.split(t) for t in was]         # (the news before it, what was written)
        said = [t.strip() for _, t in split]
        at = next((i for i in reversed(range(len(said))) if said[i] == old), None)
        if at is None:
            at = next((i for i in reversed(range(len(said))) if len(said[i]) > CUT and cut(said[i]).strip() == old), None)
        if at is None:
            return None
        done.append(at)
        head = split[at][0]
        if new:
            was[at] = f"{head}\n\n{new}" if head else new
        else:
            del was[at]
            gone.append(head)
        return was

    if old:
        message_queue.change(files(sid)["queue"], edit)
    for head in filter(None, gone):
        pm_news.give_back_of(sid, head)
    return bool(done)


def take_left(sid):
    """What waits with no turn to take it (a Stop, a turn that failed to start), oldest first, and the queue empty;
    [] when none, or while a turn runs (it takes its own). What a killed turn.py had given to Claude, unread, is first:
    not of a run on another computer, whose turn.py gives its own back"""
    if running(sid):
        return []
    f = files(sid)
    if not remote_run(sid):
        sent.recover(f["sent"], f["queue"])
    return message_queue.take(f["queue"])


def put_back(sid, texts):
    """What take_left gave, when the turn it was for didn't start"""
    message_queue.requeue(files(sid)["queue"], texts)


STOP_S = 20     # how long a Stop waits for systemd to end the turn's unit


def stop(sid):
    import remote
    if remote.where(sid):           # also one whose launch broke off before its marker (#4706)
        return remote.stop(sid)
    if systemd_here():
        try:
            subprocess.run(["systemctl", "--user", "stop", unit(sid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=STOP_S)
        except subprocess.TimeoutExpired:
            # A line the user reads, not Python's TimeoutExpired (#4709): systemd goes on stopping it meanwhile
            raise ValueError(f"The run didn't stop within {STOP_S} s: it is still ending "
                             f"(systemctl --user status {unit(sid)}).") from None
        return
    # Only our own turn.py: a pid file left by a crash may name another process by now (#4704)
    pid = pid_of(sid) or int((held(sid) or {}).get("pid") or 0)
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass            # it ended meanwhile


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
    if not pid or remote_run(sid):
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


SESSION = "session"     # allow's third value: Allow for this session (session_allow.py, #4956)
ANSWERS = {"allow": True, "deny": False, SESSION: SESSION}      # a CLI's answer word, as allow


def said_answer(allow):
    """How a CLI says what it answered"""
    return "allowed for this session." if allow == SESSION else "allowed." if allow else "denied."


def answer(sid, allow, chosen=(), said="", request=None):
    """Allow or Deny what the turn waits for; allow SESSION: Allow for this session, the kind the ask names (its
    session, permit.py) let through for the rest of the session without a card. chosen: an AskUserQuestion's answers, one per question in order (a
    label, or the user's own words), which allow it. said: the user's words in place of the choices (a card of
    several questions answered from the message field, #3929), which go with deny: Claude reads them (permit.py).
    request: the id of the ask the user was shown; refused when the turn asks something else by now (#4777)"""
    ask = asking(sid)
    if not ask:
        raise ValueError("Claude isn't asking anything now.")
    if request is not None and ask.get("id") != request:
        raise ValueError("It asks something else now: read it again")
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
    if allow == SESSION and not ask.get("session"):
        raise ValueError("This one can't be allowed for the session: allow it once, or deny it.")
    path = files(sid)["answer"]
    out = {"id": ask["id"], "answer": "allow" if allow else "deny"}
    if allow == SESSION:
        out["session"] = True
    if chosen:
        out["answers"] = dict(zip(asked, chosen))
    if said:
        out["said"] = said
    private.write(path, json.dumps(out, ensure_ascii=False))
    return ask


# A turn's own events run to megabytes (98 runs held 237 MB, 29 000 lines): parsing them all for the last end took
# 0.7 s of CPU, every 2 s while Tasks showed (#3989). The end is a line of ours, written last, so it is looked for
# from the file's end backwards, a block at a time, and only lines that name it are parsed.
END_MARK = b'"nightdrive_end"'
TURN_MARK = b'"nightdrive_turn"'
BLOCK = 65536
INTERRUPTED = "Interrupted"


def _last_mark(sid, marks):
    """The last of our own lines whose type is one of marks ({type: …}), {} when none"""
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
                if not any(m in line for m in marks):
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("type", "").encode() in (m.strip(b'"') for m in marks):
                    return e
    return {}


def last_end(sid):
    """The last turn's nightdrive_end event, {} before one ended"""
    return _last_mark(sid, (END_MARK,))


def outcome(sid, now=None):
    """How the last turn ended: its nightdrive_end, {} before one. A turn that began and never ended while its turn.py
    has gone (a power cut, a crash, a kill -9) ended in error, "Interrupted", at its own start (#4704): read as the
    turn before's end it showed done, its reply long read, and a first turn showed nothing at all. Not for a run on
    another computer, whose mirror is revived (pid_of) and brings the host's own end"""
    e = _last_mark(sid, (END_MARK, TURN_MARK))
    if e.get("type") != "nightdrive_turn":
        return e
    if (running(sid) if now is None else now) or held(sid) or remote_run(sid):
        return last_end(sid)
    return {"type": "nightdrive_end", "status": "error", "message": INTERRUPTED, "at": e.get("at", 0)}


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
    (the running turn's start, ms), background (what it runs beside that, background()), waits (its turn ended well and
    Claude goes on by itself once that ends, background_work.waits), waitedOut (when commands alone stopped or stop
    counting as that, ms; 0 for no limit)}"""
    now = running(sid)
    last = outcome(sid, now)
    works = background(sid)
    queued = len(message_queue.texts(files(sid)["queue"]))
    if queued and taking(sid):
        queued = 0          # the running turn takes it within a moment (#4308): sent, not waiting
    return {"running": now, "queued": queued, "status": last.get("status", ""),
            "message": last.get("message", ""), "at": last.get("at", 0), "ask": asking(sid),
            "started": started(sid), "background": works,
            "waits": not now and last.get("status") == "done" and background_work.waits(works),
            "waitedOut": background_work.limit(works)}


# A session with any of these is read whole by every(): a turn runs or was cut off, Claude is kept for its background
# commands, something is written or asked, or it runs on another computer, whose mirror pid_of revives
LIVE = {".pid", ".hold", ".queue", ".ask.json", ".remote"}


def every():
    """Each session that has run inside Tasks: {sid: state}. One look at the folder tells which are at rest, and their
    last end is kept (run_ends.py): state() for each of the 1 800 took 0.2 s of every poll (#5782)"""
    has, sids = {}, []              # {sid: {ending: its file}}, and those with a SID.json, in the folder's order
    try:
        with os.scandir(RUNS) as found:
            for e in found:
                sid, dot, rest = e.name.partition(".")
                has.setdefault(sid, {})[dot + rest] = e
                if sid and rest == "json":
                    sids.append(sid)
    except OSError:
        return {}
    kept, ends, new, out = run_ends.read(), {}, False, {}
    for sid in sids:
        events = has[sid].get(".jsonl") if LIVE.isdisjoint(has[sid]) else None
        stamp = run_ends.stamp(events) if events else None
        end = stamp and run_ends.hit(kept, sid, stamp)
        if stamp and not end:
            last = _last_mark(sid, (END_MARK, TURN_MARK))
            if last.get("type") == "nightdrive_end":
                end, new = [*stamp, last.get("status", ""), last.get("message", ""), last.get("at", 0)], True
        if not end:
            out[sid] = state(sid)   # also a turn that began since the folder was read, or was cut off
            continue
        ends[sid] = end
        out[sid] = {"running": False, "queued": 0, "status": end[3], "message": end[4], "at": end[5], "ask": None,
                    "started": 0, "background": [], "waits": False, "waitedOut": 0}
    if new or len(ends) != len(kept):
        run_ends.write(ends)
    return out
