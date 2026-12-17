#!/usr/bin/env python3
"""Tasks on the computer a project's folder is on (#4203, remote.py): what an ssh connection from Tasks runs there,
unpacked beside turn.py and permit.py. remote_agent.main(args), args [op, …]:
- check PATH       the folder, Claude Code, Python, systemd and lingering there, for `tasks folder`
- launch {spec, queue}  a turn of the session: its spec written, its queue as Tasks has it, turn.py started in a
                   transient systemd user unit (setsid without a user manager); or, when Claude is kept for its
                   background commands (SID.hold), only the spec: Tasks queues the prompt for it
- stop SID         ends the turn, as Tasks' Stop does here
- put {sid}        files pasted into a message (remote_files.py, #4309), on stdin: a line {name} per file, then its
                   bytes as lines {data: base64}; written in ~/.cache/nightdrive/pasted/SID/, their paths answered
- serve {sid, events, transcript, taken, calls}  the mirror's connection (mirror.py): until stdin ends, sends
                   what is new in SID.jsonl and Claude Code's transcript from the places given (all of it
                   again after a reset: a file cut or made again, events_id/transcript_id its inode as it was),
                   what turn.py and permit.py took from the queue (SID.taken), the calls to Nightdrive's tools
                   (SID.calls.jsonl, remote_tools.py, #4204) and the run's state; takes the queue Tasks has, the
                   answers (Allow/Deny) and the tools' results to write here
Answers and messages are JSON lines on stdout.

The queue here is a copy of the one in Tasks: only the mirror writes it, under SID.queue.lock, and only when it has
seen everything taken so far (seen), so a message taken meanwhile isn't put back. A message that comes while no turn
runs (it was written as the last one ended) starts a turn, as turn.py's own last look does for a run in Tasks.

Standard library and Python 3.9 only (an older Linux host's), as turn.py: a host has nothing of Nightdrive installed.
"""

import fcntl
import glob
import json
import os
import pwd
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import message_queue  # noqa: E402
import pid_check  # noqa: E402
import private  # noqa: E402
import sent  # noqa: E402  (beside it in the bundle, as turn.py)
TURN = HERE / "turn.py"
RUNS = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive/remote-runs"
# Where Claude Code's installer and npm put it; a non-interactive ssh's PATH has none of them
CLAUDES = ("~/.local/bin/claude", "~/.claude/local/claude", "~/.npm-global/bin/claude", "~/.bun/bin/claude",
           "/usr/local/bin/claude", "/opt/homebrew/bin/claude", "/usr/bin/claude")
TAKEN_ENV = "NIGHTDRIVE_TAKEN"      # turn.take_queue then writes down what it takes
POLL = 0.3          # s
BEAT = 10           # s: the state is sent at least this often, so the mirror knows the link is alive
CHUNK = 1 << 20     # bytes of a file in one message
FIRST_LINE = 4096   # bytes of a file's start that identity hashes (a turn's first line is shorter)
FIND_EVERY = 2      # s: how often a transcript not there yet is looked for
PASTED_DAYS = 30    # a session's pasted files are kept on the host this long after the last came
SESSION_DAYS = 30   # a session's run files too, after anything last touched them (drop_old_sessions)
USER_UMASK = 0o022  # the login's, as main found it
STARTED_WAIT = 3    # s: launch waits for turn.py's pid file


def path(sid, suffix):
    return RUNS / f"{sid}{suffix}"


def unit(sid):
    return f"nightdrive-remote-task-{sid[:8]}"


def say(obj):
    # ASCII: a lone surrogate in a tool call's arguments (JSON may carry one) can't be written as UTF-8, and serve
    # died of it on every connection, the run's state never coming (#4709)
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def user():
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        return os.environ.get("USER", "")


def claude_path():
    given = os.environ.get("NIGHTDRIVE_CLAUDE")
    for c in ((given,) if given else ()) + CLAUDES:
        p = os.path.expanduser(c)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return shutil.which("claude") or ""


def systemd_here():
    run = os.environ.get("XDG_RUNTIME_DIR") or ""
    return bool(run) and os.path.exists(os.path.join(run, "systemd/private")) and bool(shutil.which("systemd-run"))


def linger():
    """Whether the user manager outlives the last login (loginctl), None when that can't be told"""
    try:
        p = subprocess.run(["loginctl", "show-user", user(), "-p", "Linger", "--value"], capture_output=True,
                           text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    v = p.stdout.strip()
    return v == "yes" if v in ("yes", "no") else None


def full(d):
    return os.path.abspath(os.path.expanduser(d))


def alive(file):
    """The pid in a pid file while it is turn.py's for its session, else 0 (pid_check, #4704: a file a crash left
    may name another process by now, which Stop would have ended)"""
    return pid_check.pid(file, file.name.split(".")[0], ("turn.py",))


def read_json(file):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(file, obj):
    tmp = file.with_suffix(file.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, file)


# check, launch, stop

def check(d):
    return {"dir": full(d), "exists": os.path.isdir(full(d)), "claude": claude_path(), "user": user(),
            "python": "%d.%d" % sys.version_info[:2], "systemd": systemd_here(),
            "linger": linger() if systemd_here() else None}


def launch(a):
    spec = a["spec"]
    sid = spec["sid"]
    d = full(spec["dir"])
    if not os.path.isdir(d):
        return {"error": f"No such folder on this host: {d}"}
    claude = claude_path()
    if not claude:
        return {"error": "Claude Code isn't on the host (looked in ~/.local/bin and on PATH): install it there."}
    if alive(path(sid, ".pid")):
        return {"error": "A turn of this session runs on the host already: what you write waits for it."}
    spec.update(dir=d, claude=claude)
    private.folder(RUNS)
    drop_old_sessions(sid)
    # None of its files here (a new session, or one drop_old_sessions removed): the mirror's places in them are old
    fresh = not any(path(sid, s).exists() for s in (".jsonl", ".calls.jsonl", ".taken", ".returned"))
    # Nightdrive's tools as Tasks' computer lists them for this session (remote_calls.tools): turn.py gives Claude
    # remote_tools.py with them, which writes the calls for the mirror
    tools = [t for t in a.get("tools") or [] if isinstance(t, dict)]
    if tools:
        write_json(path(sid, ".tools.json"), tools)
    spec["remote_tools"] = bool(tools)
    write_json(path(sid, ".json"), spec)
    if alive(path(sid, ".hold")):
        return {"held": True}
    with locked(sid):
        put_queue(sid, a.get("queue") or [])
    return dict(start(sid), fresh=fresh, linger=linger() if systemd_here() else None, claude=claude)


def start(sid):
    """turn.py for the session's spec, in a unit of its own; {started} or {error}"""
    env = {"NIGHTDRIVE_RUNS": str(RUNS), TAKEN_ENV: "1",
           # Claude's own commands get the login's PATH and the folder Claude Code is in, not the user manager's
           "PATH": os.pathsep.join([os.path.dirname(claude_path()), os.environ.get("PATH") or "/usr/bin:/bin"])}
    argv = [sys.executable, str(TURN), sid]
    if systemd_here():
        p = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit(sid)}",
                            *[f"--setenv={k}={v}" for k, v in env.items()], "--property=KillMode=mixed", *argv],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        if p.returncode:
            return {"error": "systemd-run on the host: " + ((p.stderr or p.stdout).strip() or "failed")}
    else:
        # The login's umask: turn.py gives it to Claude, for what it makes in the project
        subprocess.Popen(argv, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, umask=USER_UMASK)
    end = time.time() + STARTED_WAIT
    while time.time() < end and not alive(path(sid, ".pid")):
        time.sleep(0.05)
    path(sid, ".failed").unlink(missing_ok=True)
    return {"started": True}


def stop(sid):
    if systemd_here():
        subprocess.run(["systemctl", "--user", "stop", unit(sid)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    else:
        pid = alive(path(sid, ".pid")) or alive(path(sid, ".hold"))
        if pid:
            os.kill(pid, signal.SIGTERM)
    return {"stopped": True}


# The queue, a copy of Tasks'

@contextmanager
def locked(sid):
    private.folder(RUNS)
    with open(path(sid, ".queue.lock"), "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def taken(sid, suffix=".taken"):
    """What turn.py and permit.py took from the queue so far, in order; suffix ".returned": what turn.py gave back,
    never read in by a Claude that was stopped (turn.give_back, #4308)"""
    try:
        lines = path(sid, suffix).read_text(encoding="utf-8").split("\n")      # not splitlines: message_queue
    except OSError:
        return []
    out = []
    for line in filter(None, lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            out.append("")
    return out


def queued(sid):
    return message_queue.texts(path(sid, ".queue"))


def put_queue(sid, texts):
    """The queue as texts, whole (under the lock)"""
    message_queue.write(path(sid, ".queue"), texts)


def was_stopped(sid):
    """Whether the last turn that ended here was stopped (turn.py's end line), not failed or finished"""
    try:
        with open(path(sid, ".jsonl"), encoding="utf-8", errors="replace") as f:
            ends = [line for line in f if '"nightdrive_end"' in line]
    except OSError:
        return False
    for line in reversed(ends):         # Claude's own events may hold the word too
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "nightdrive_end":
            return e.get("status") == "cancelled"
    return False


def sync_queue(sid, texts, seen):
    """Tasks' queue here, when Tasks has seen all that was taken; a message new here with no turn to take it starts
    one, but not one a stopped turn gave back: it waits, as on Tasks' own computer, or the Stop would start Claude
    again (#4540). Returns whether it was written"""
    with locked(sid):
        if len(taken(sid)) != seen:
            return False
        before = queued(sid)
        put_queue(sid, texts)
    new = [t for t in texts if t not in before]
    if new and (was_stopped(sid) or path(sid, ".failed").exists()):
        back = taken(sid, ".returned")
        new = [t for t in new if t not in back]
    if new and not alive(path(sid, ".pid")) and not alive(path(sid, ".hold")):
        kick(sid)
    return True


def kick(sid):
    """A turn for what waits in the queue, as turn.py would have taken it had it come a moment earlier"""
    os.environ[TAKEN_ENV] = "1"
    os.environ["NIGHTDRIVE_RUNS"] = str(RUNS)
    sys.path.insert(0, str(HERE))
    from turn import take_queue
    spec = read_json(path(sid, ".json"))
    if not spec:
        return
    before = len(taken(sid))
    prompt = take_queue(path(sid, ".queue"))
    if prompt:
        spec["prompt"] = prompt
        write_json(path(sid, ".json"), spec)
        try:
            got = start(sid)
        except (OSError, subprocess.SubprocessError) as e:
            got = {"error": f"Starting the turn on the host: {e}"}
        if got.get("error"):
            unstarted(sid, taken(sid)[before:], got["error"])


def unstarted(sid, texts, why):
    """A turn kick couldn't start (#4703, #4706): what it took goes back to Tasks' queue, first (SID.returned, which
    the mirror puts back), the run ends in error with why, and SID.failed keeps sync_queue from starting it again
    for the same messages until a launch (the user's Retry or a new message) does"""
    from turn import give_back
    path(sid, ".failed").write_text(why + "\n", encoding="utf-8")
    give_back(path(sid, ".queue"), [t for t in texts if t])
    with open(path(sid, ".jsonl"), "a", encoding="utf-8") as out:
        out.write(json.dumps({"type": "nightdrive_end", "status": "error", "message": why,
                              "at": int(time.time() * 1000)}, ensure_ascii=False) + "\n")


# serve: the mirror's connection

def find_transcript(sid, spec):
    conf = ((spec or {}).get("env") or {}).get("CLAUDE_CONFIG_DIR") or os.environ.get("CLAUDE_CONFIG_DIR")
    dirs = [conf] if conf else [str(Path.home() / ".claude")] + sorted(glob.glob(str(Path.home() / ".claude-*")))
    for d in dirs:
        found = glob.glob(os.path.join(d, "projects", "*", f"{sid}.jsonl"))
        if found:
            return Path(found[0])
    return None


def identity(f, st):
    """The open file's inode and its first line's hash, "" while that line is unfinished: turn.py's cut renames a new
    file over SID.jsonl (#4922), and a freed inode comes back soon on ext4, but the cut one starts with a turn's line
    whose time is its own"""
    import hashlib
    f.seek(0)
    head = f.read(FIRST_LINE)
    end = head.find(b"\n")
    if end < 0 and len(head) < FIRST_LINE:
        return ""
    return f"{st.st_ino}:{hashlib.sha1(head[:end + 1] if end >= 0 else head).hexdigest()[:16]}"


def tail(name, file, at, ids=None):
    """What is new in file after at, whole lines, as messages; returns the new place. ids[name] is the file's identity
    as the mirror last had it: a cut file may have grown past at again before this looks (or while the link was
    down), so its size alone wouldn't tell. All read from one open file, so a cut meanwhile isn't read from at"""
    if file is None:
        return at
    ids = {} if ids is None else ids
    try:
        with open(file, "rb") as f:
            st = os.fstat(f.fileno())
            size, ident = st.st_size, identity(f, st)
            if size < at or (at and ident and ids.get(name) and ids[name] != ident):    # made again, or cut
                say({"op": "reset", "file": name})                                      # the mirror starts over
                at = 0
            if ident:
                ids[name] = ident
            while at < size:
                f.seek(at)
                data = f.read(min(size - at, CHUNK))
                cut = data.rfind(b"\n")
                if cut < 0 and len(data) < CHUNK:
                    break                       # a line still being written
                data = data[:cut + 1] if cut >= 0 else data
                say({"op": "tail", "file": name, "at": at, "to": at + len(data), "id": ident,
                     "data": data.decode("utf-8", "replace")})
                at += len(data)
    except OSError:
        pass
    return at


def state(sid):
    pid = alive(path(sid, ".pid"))
    started = 0
    if pid:
        try:
            started = int(path(sid, ".pid").stat().st_mtime * 1000)
        except OSError:
            pid = 0
    hold = read_json(path(sid, ".hold")) if alive(path(sid, ".hold")) else None
    spec = read_json(path(sid, ".json")) or {}
    try:
        calls = path(sid, ".calls.jsonl").stat().st_size
    except OSError:
        calls = 0
    # What the running turn takes at once (#4308, turn.feed's SID.live) and what it was given and hasn't read in
    live = bool(pid) and path(sid, ".live").exists()
    return {"running": bool(pid), "started": started, "hold": (hold or {}).get("tasks") if hold else None,
            "ask": read_json(path(sid, ".ask.json")) if pid else None, "mode": spec.get("mode", ""), "calls": calls,
            "launch": spec.get("launch") or "",
            "live": live, "sent": sent.texts(path(sid, ".sent")) if pid else []}


def tail_calls(sid, at):
    """The tools' calls written since at, whole lines (a call carries its files: no chunks), as one message;
    returns the new place"""
    file = path(sid, ".calls.jsonl")
    try:
        size = file.stat().st_size
    except OSError:
        return at
    if size < at:
        at = 0                          # the runs folder was emptied: the mirror skips the ids it has done
    if size == at:
        return at
    with open(file, "rb") as f:
        f.seek(at)
        data = f.read(size - at)
    cut = data.rfind(b"\n")
    if cut < 0:
        return at                       # a call still being written
    calls = []
    for raw in data[:cut + 1].splitlines():
        try:
            c = json.loads(raw)
        except ValueError:
            continue
        if isinstance(c, dict) and c.get("id"):
            calls.append(c)
    say({"op": "calls", "at": at, "to": at + cut + 1, "calls": calls})
    return at + cut + 1


def put_result(sid, cid, result):
    """A call's answer, for remote_tools.py when it still waits for it (an answer sent again after a dropped link
    may be one taken already)"""
    d = path(sid, ".results")
    name = "".join(ch for ch in str(cid) if ch.isalnum())
    if name and (d / f"{name}.wait").exists():
        write_json(d / f"{name}.json", result)


def drop_old_results(sid, days=1):
    """Answers no call took and marks of calls that ended without a word (a stopped turn): gone after a day"""
    for f in path(sid, ".results").glob("*") if path(sid, ".results").is_dir() else ():
        try:
            if time.time() - f.stat().st_mtime > days * 86400:
                f.unlink()
        except OSError:
            pass


def drop_old_sessions(keep):
    """The files of the sessions here that nothing has touched for SESSION_DAYS (#4707): a run's stream, its tools'
    calls with the files they carried, its results. Not one running or held, nor keep, the one launching. One
    continued later starts its files again, and the mirror its places (tail's reset)"""
    newest = {}
    for f in RUNS.iterdir():
        sid = f.name.split(".")[0]
        try:
            newest[sid] = max(newest.get(sid, 0), f.stat().st_mtime)
        except OSError:
            continue
    cutoff = time.time() - SESSION_DAYS * 86400
    for sid, at in newest.items():
        if sid in (keep, "") or at > cutoff or alive(path(sid, ".pid")) or alive(path(sid, ".hold")):
            continue
        for f in RUNS.glob(f"{glob.escape(sid)}.*"):
            if f.is_dir():
                shutil.rmtree(f, ignore_errors=True)
            else:
                f.unlink(missing_ok=True)


def pasted(sid):
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base, "nightdrive", "pasted", os.path.basename(sid))


def put(a):
    """The files given on stdin, written whole (a .part renamed) under pasted(sid): {paths}"""
    import base64
    d = pasted(a["sid"])
    private.folder(d.parent)            # what the user pasted is theirs alone (#4707)
    private.folder(d)
    for old in d.parent.iterdir():      # a session's copies go a month after its last
        if old != d and time.time() - old.stat().st_mtime > PASTED_DAYS * 86400:
            shutil.rmtree(old, ignore_errors=True)
    paths, out, part = [], None, None

    def close():
        if out:
            out.close()
            os.replace(part, part.with_suffix(""))
    for line in sys.stdin:
        msg = json.loads(line)
        if "name" in msg:
            close()
            name = os.path.basename(str(msg["name"])) or "file"
            part = d / (name + ".part")
            out = open(part, "wb")
            paths.append(str(d / name))
        elif out and "data" in msg:
            out.write(base64.b64decode(msg["data"]))
    close()
    return {"paths": paths}


def serve(a):
    sid = a["sid"]
    at = {"events": int(a.get("events") or 0), "transcript": int(a.get("transcript") or 0)}
    ids = {k: str(a.get(k + "_id") or "") for k in at}     # the files' inodes as the mirror had them (tail)
    seen = int(a.get("taken") or 0)
    back = int(a.get("returned") or 0)
    calls_at = int(a.get("calls") or 0)
    drop_old_results(sid)
    inbox = queue.Queue()

    def read():
        for line in sys.stdin:
            try:
                inbox.put(json.loads(line))
            except ValueError:
                pass
        inbox.put(None)
    threading.Thread(target=read, daemon=True).start()

    spec = read_json(path(sid, ".json"))
    transcript, looked = None, 0.0
    last, beat = None, 0.0
    while True:
        if transcript is None and time.time() - looked > FIND_EVERY:
            transcript, looked = find_transcript(sid, spec), time.time()
        at["events"] = tail("events", path(sid, ".jsonl"), at["events"], ids)
        at["transcript"] = tail("transcript", transcript, at["transcript"], ids)
        calls_at = tail_calls(sid, calls_at)
        took = taken(sid)
        if seen > len(took):            # the host's runs folder was emptied: from the start again
            seen = 0
        if len(took) > seen:
            say({"op": "taken", "texts": took[seen:], "count": len(took)})
            seen = len(took)
        given = taken(sid, ".returned")
        if back > len(given):
            back = 0
        if len(given) > back:
            say({"op": "returned", "texts": given[back:], "count": len(given)})
            back = len(given)
        now = state(sid)
        if now != last or time.time() - beat > BEAT:
            say(dict(now, op="state"))
            last, beat = now, time.time()
        try:
            msg = inbox.get(timeout=POLL)
        except queue.Empty:
            continue
        while msg is not None:
            if msg.get("op") == "queue":
                sync_queue(sid, [t for t in msg.get("texts") or [] if isinstance(t, str)], int(msg.get("seen") or 0))
            elif msg.get("op") == "answer" and isinstance(msg.get("answer"), dict):
                write_json(path(sid, ".answer.json"), msg["answer"])
                say({"op": "answered", "id": msg["answer"].get("id")})
            elif msg.get("op") == "result" and isinstance(msg.get("result"), dict):
                put_result(sid, msg.get("id"), msg["result"])
            try:
                msg = inbox.get_nowait()
            except queue.Empty:
                break
        if msg is None:
            return


def main(args):
    global USER_UMASK
    USER_UMASK = private.umask()        # a run's files hold its conversation: its user's alone (#4707)
    op = args[0]
    try:
        if op == "serve":
            serve(args[1])
            return
        out = {"check": lambda: check(args[1]), "launch": lambda: launch(args[1]),
               "stop": lambda: stop(args[1]), "put": lambda: put(args[1])}[op]()
    except (OSError, subprocess.SubprocessError, KeyError, ValueError) as e:
        out = {"error": f"{op} on the host: {e}"}
    say(out)


if __name__ == "__main__":
    main([sys.argv[1], json.loads(sys.argv[2])])
