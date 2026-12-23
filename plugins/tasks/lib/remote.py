#!/usr/bin/env python3
"""A project whose folder is on another computer (#4203, part of #4186): `tasks folder LIST HOST:PATH`, the folder
written as scp writes one (HOST an ssh name: a Host in ~/.ssh/config, or user@host).

Its runs work there and Tasks shows them as its own:
- **On the host** the same turn.py and permit.py run, in a transient systemd user unit (remote_agent.py starts it), so
  a run goes on when the connection drops or this computer sleeps. Its runs folder is the host's
  (~/.local/state/nightdrive/remote-runs), Claude Code its own, found by its full path (a non-interactive ssh has a
  short PATH). Only the standard library of Python 3.9 there (an older Linux host's), and nothing installed by hand: each
  connection brings what it runs (BUNDLE), unpacked once per version into ~/.local/share/nightdrive/remote.
- **Here** mirror.py keeps the run's files, over one ssh connection: SID.jsonl, SID.ask.json and Claude Code's
  transcript come in, SID.queue and SID.answer.json go out, and SID.pid says a turn runs (the mirror's pid). The
  window, `tasks thread`, Allow/Deny and the queue then read and write the same files as for a run here.
- No worktree, Try or Land (Jari 2.12., #4186: the host's own CLAUDE.md decides how it works there), and the
  session's MCP servers are the host's own Claude Code's, and Nightdrive's tools for its task, Inbox and the
  project manager (#4204): remote_tools.py there writes each call down, and the mirror makes it here
  (remote_calls.py) as this session.

Every connection is `ssh HOST python3 -c BOOT`: BOOT reads one line, a small program (STAGE) that unpacks the bundle
when the host hasn't this version yet (it asks for it with a line, "bundle") and then runs remote_agent.main(args),
whose answers are JSON lines on stdout.
"""

import ast
import base64
import fcntl
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import threading
import time
import uuid
import zlib
from pathlib import Path

import message_queue
import private
import remote_calls
import runs

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MIRROR = HERE / "mirror.py"
# What runs on the host, as the repo has it (permit.py finds config/mcp two folders up): these programs and what they
# import of the repo (bundle_files), so the part of Nightdrive's MCP server permit.py is built on too. Not a list kept
# by hand: #5554's config/mcp/grants.py, new to registry.py and missing from one, broke every remote session's
# permission server, and with it each tool call (#5612). remote_test checks the bundle runs alone
ENTRIES = tuple(f"plugins/tasks/lib/{n}.py" for n in ("remote_agent", "turn", "permit", "remote_tools"))
# Where an import is looked for, after the importing file's own folder: the folders these programs put on sys.path
IMPORT_DIRS = ("plugins/tasks/lib", "config/mcp", "config/signals")
# ssh itself; a test gives another command (one that runs it here), and an option or two can come with it
SSH = shlex.split(os.environ.get("NIGHTDRIVE_TASKS_SSH") or "ssh")
# No password question (nobody sees it), and a dead link noticed within ~30 s, so the mirror connects again
SSH_OPTS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=10",
            "-o", "ServerAliveCountMax=3")
BOOT = "import sys,zlib,base64;exec(zlib.decompress(base64.b64decode(sys.stdin.readline())))"
# HOST:PATH: a host has no slash, colon or space, and a local path begins with / ~ or . anyway. Nor a dash first: ssh
# would read it as an option (-oProxyCommand=…), #4709; its command lines have -- before the host too
HOST_PATH = re.compile(r"^([^\s/:~.-][^\s/:]*):(\S.*)$")
CALL_TIMEOUT = 60       # s: a launch, stop or check
# s: for the host's first line (ssh's ConnectTimeout, then Python starting there); a link that dies just then would
# otherwise leave connect waiting for good (#4706)
FIRST_TIMEOUT = 45
STARTED_WAIT = 8        # s: how long launch waits for the mirror to say the turn runs, so the window shows it
REVIVE_EVERY = 30       # s: at most this often a mirror is started again for a run whose mirror ended
# What the host's turn gets of the environment Tasks gives a turn here: the rest are this computer's paths
REMOTE_ENV = ("NIGHTDRIVE_TASKS_PERMISSION_MODE", "NIGHTDRIVE_TASKS_KEEP_EVENTS")
# What the mirror needs of the caller's environment (a systemd unit starts with the user manager's)
MIRROR_ENV = runs.PASS + ("NIGHTDRIVE_TASKS_SSH", "SSH_AUTH_SOCK", "HOME")

STAGE = '''
import os, sys, io, base64, shutil, tarfile, time, zlib
H = {hash!r}
top = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nightdrive", "remote")
root = os.path.join(top, H)
if not os.path.isfile(os.path.join(root, "ok")):
    sys.stdout.write("bundle\\n")
    sys.stdout.flush()
    tmp = root + ".%d" % os.getpid()
    tarfile.open(fileobj=io.BytesIO(zlib.decompress(base64.b64decode(sys.stdin.readline())))).extractall(tmp)
    open(os.path.join(tmp, "ok"), "w").close()
    try:
        os.rename(tmp, root)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
    for old in os.listdir(top):
        p = os.path.join(top, old)
        if old != H and time.time() - os.path.getmtime(p) > 7 * 86400:
            shutil.rmtree(p, ignore_errors=True)
else:
    sys.stdout.write("ready\\n")
    sys.stdout.flush()
sys.path.insert(0, os.path.join(root, "plugins", "tasks", "lib"))
import remote_agent
remote_agent.main({args!r})
'''

_bundle = None


def parse(folder):
    """(host, path there) of HOST:PATH, None for a folder here"""
    m = HOST_PATH.match(folder or "")
    return (m.group(1), m.group(2)) if m else None


def join(host, path):
    return f"{host}:{path}"


def files(sid):
    return {k: runs.RUNS / f"{sid}{s}" for k, s in (("remote", ".remote"), ("mirror", ".mirror.json"),
                                                  ("lock", ".mirror.lock"), ("transcript", ".transcript.jsonl"),
                                                  ("revive", ".revive"), ("calls", ".calls.json"),
                                                  ("carried", ".carried.json"), ("stopped", ".stopped"),
                                                  ("unclear", ".unclear.json"))}


def transcript(sid):
    """Where the mirror keeps the session's transcript (work.transcript looks here first)"""
    return files(sid)["transcript"]


def folder_of(sid):
    """HOST:PATH of a session run on another computer, "" for one run here"""
    try:
        return files(sid)["remote"].read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def said(where):
    """The folder in words, for a prompt: PATH on HOST"""
    there = parse(where)
    return f"{there[1]} on {there[0]}" if there else where


def shell_path(path):
    """The path quoted for the shell of the command ssh runs there (#4709): a space in it broke the cd. ~/ stays
    outside the quotes, for that shell to expand"""
    home = re.match(r"~[A-Za-z0-9._-]*(?=/|$)", path)
    if not home:
        return shlex.quote(path)
    rest = path[home.end():].lstrip("/")
    return home.group() + ("/" + shlex.quote(rest) if rest else "")


def terminal_hint(where, sid):
    host, path = parse(where)
    there = shell_path(path)
    return (f"This session runs on {host}: open it there with `ssh -t {host} "
            f"{shlex.quote(f'cd {there} && claude --resume {sid}')}`.")


# The connection

def bundle_files():
    """ENTRIES and every file of the repo they import, at any depth (a function's own imports too): the names an
    import gives, looked for as NAME.py in the importing file's folder and then IMPORT_DIRS', as Python would find
    them there; the standard library's are none of them"""
    found, todo = [], list(ENTRIES)
    while todo:
        rel = todo.pop(0)
        if rel in found:
            continue
        found.append(rel)
        for node in ast.walk(ast.parse((REPO / rel).read_text(encoding="utf-8"), rel)):
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                names = [node.module.split(".")[0]]
            else:
                continue
            for name in names:
                for folder in (str(Path(rel).parent), *IMPORT_DIRS):
                    if (REPO / folder / f"{name}.py").is_file():
                        todo.append(f"{folder}/{name}.py")
                        break
    return tuple(found)


def bundle():
    """(hash, the line that carries it): the files a host runs, as a gzipped tar, base64 on one line"""
    global _bundle
    if _bundle is None:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for rel in sorted(bundle_files()):     # sorted: the same files give the same hash
                data = (REPO / rel).read_bytes()
                info = tarfile.TarInfo(rel)
                info.size, info.mode, info.mtime = len(data), 0o644, 0
                tar.addfile(info, io.BytesIO(data))
        raw = buf.getvalue()
        _bundle = (hashlib.sha256(raw).hexdigest()[:16], base64.b64encode(zlib.compress(raw, 9)) + b"\n")
    return _bundle


def ssh_argv(host):
    return [*SSH, *SSH_OPTS, "--", host, "python3 -u -c " + shlex.quote(BOOT)]


class Unclear(ValueError):
    """The host may have done what was asked: the connection ended, or the time ran out, before its answer"""
    unclear = True      # runs.launch keeps the spec of a launch that ended so


def connect(host, args):
    """An ssh connection to host running remote_agent.main(args), the bundle given when it asks: the process, with
    its stdin and stdout as text lines (stderr: ssh's and Python's complaints)"""
    h, line = bundle()
    stage = base64.b64encode(zlib.compress(STAGE.format(hash=h, args=args).encode("utf-8"))) + b"\n"
    p = subprocess.Popen(ssh_argv(host), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timer = threading.Timer(FIRST_TIMEOUT, p.kill)
    timer.daemon = True
    timer.start()
    try:
        p.stdin.write(stage)
        p.stdin.flush()
        first = p.stdout.readline().strip()
        timer.cancel()
        if first == b"bundle":
            p.stdin.write(line)
            p.stdin.flush()
        elif first != b"ready":
            p.kill()
            raise ValueError(unreachable(host, p))
    except BrokenPipeError:
        p.kill()
        raise ValueError(unreachable(host, p))
    finally:
        timer.cancel()
    return p


def unreachable(host, p):
    try:
        err = p.stderr.read().decode("utf-8", "replace").strip()
    except (OSError, ValueError):
        err = ""
    last = err.splitlines()[-1] if err else "no answer"
    if "python3" in err and ("not found" in err or "No such file" in err):
        last = "it has no python3"
    return f"Couldn't reach {host} over ssh: {last}"


def call(host, args):
    """One request (launch, stop, check): remote_agent's answer, or ValueError with its error"""
    p = connect(host, args)
    try:
        p.stdin.close()
        out, err = p.communicate(timeout=CALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        p.kill()
        raise Unclear(f"{host} didn't answer in {CALL_TIMEOUT} s.")
    for raw in reversed(out.decode("utf-8", "replace").splitlines()):
        try:
            got = json.loads(raw)
        except ValueError:
            continue
        if isinstance(got, dict):
            if got.get("error"):
                raise ValueError(got["error"])
            return got
    said = err.decode("utf-8", "replace").strip().splitlines()
    raise Unclear(f"{host}: {said[-1] if said else 'no answer'}")


# What Tasks asks of a host

def check(folder):
    """The folder looked at on its host: {dir (its full path there), claude, python, systemd, linger, warning}"""
    host, path = parse(folder)
    got = call(host, ["check", path])
    if not got.get("exists"):
        raise ValueError(f"No such folder on {host}: {got.get('dir') or path}")
    warn = []
    if not got.get("claude"):
        warn.append(f"Claude Code isn't on {host} (looked in ~/.local/bin and on PATH): install it there first.")
    if got.get("systemd") and got.get("linger") is False:
        warn.append(f"Lingering is off on {host}: a run stops when your last login there ends. "
                    f"`sudo loginctl enable-linger {got.get('user') or 'USER'}` there keeps it going.")
    return dict(got, warning=" ".join(warn))


def remote_spec(spec):
    """What the host's turn.py is given: the spec without this computer's paths (its account's folder, MCP servers,
    tasks folder), its folder the host's"""
    out = {k: spec.get(k) for k in ("sid", "number", "name", "mode", "prompt", "model", "effort", "opener",
                                    "project", "system", "unruled", "deny", "sandbox")}
    out.update(dir=parse(spec["dir"])[1], mcp=None, claude="",
               env={k: v for k, v in (spec.get("env") or {}).items() if k not in runs.PASS or k in REMOTE_ENV})
    return out


def queued_texts(sid):
    return message_queue.texts(runs.files(sid)["queue"])


def launch(sid, spec):
    """runs.launch's turn on the session's host: the spec there and a turn started (or, when Claude is kept there for
    its background commands, the prompt queued for it), and the mirror running here"""
    import remote_files     # it imports this file
    host, _ = parse(spec["dir"])
    there = remote_spec(spec)
    # The files the prompt and the queue name go first, and the message names them there (#4309)
    if isinstance(there.get("prompt"), str):
        there["prompt"] = remote_files.sent_all(host, sid, [there["prompt"]])[0]
    there["launch"] = uuid.uuid4().hex      # the host's spec keeps it: the mirror tells whether this launch got there
    asked = ["launch", {"spec": there, "queue": remote_files.sent_all(host, sid, queued_texts(sid)),
                        "tools": remote_calls.tools(host)}]
    # The marker before the call (#4706): a link that breaks once the host has begun the turn leaves a run that Stop
    # and the mirror must find, or Claude works there unseen, its cards never shown and Stop finding nothing
    runs.ensure()
    marker = files(sid)["remote"]
    try:
        had = marker.read_text(encoding="utf-8")
    except OSError:
        had = None
    private.write(marker, spec["dir"] + "\n")
    files(sid)["stopped"].unlink(missing_ok=True)
    try:
        got = call(host, asked)
    except Unclear as e:
        # Begun there or not: the mirror asks the host, shows the turn when it runs, and puts the prompt in the queue
        # when the launch didn't get there or found Claude held (mirror.settle_unclear)
        private.write(files(sid)["unclear"], json.dumps({"launch": there["launch"], "text": spec["prompt"]},
                                                      ensure_ascii=False) + "\n")
        ensure_mirror(sid)
        if wait_started(sid):
            return {"started": True}
        raise Unclear(f"{e} Whether the turn began there isn't known yet: Tasks shows it once {host} answers, or "
                      "puts your message back in the queue.")
    except ValueError:
        if had is None:
            marker.unlink(missing_ok=True)
        else:
            private.write(marker, had)   # the run it named, perhaps on another host, is still the one
            ensure_mirror(sid)      # an earlier turn may run there ("runs already"): shown, and Stop reaches it
        raise
    if got.get("held"):
        runs.say(sid, spec["prompt"])
    if got.get("fresh"):
        forget_places(sid)
    ensure_mirror(sid)
    wait_started(sid)
    return got


def forget_places(sid):
    """The host's run files are new (#4707: it removes a session's after a month): the mirror reads them from their
    start, not from where it got to in the old ones, which would put it mid-line. Claude Code's transcript there is
    the same file: its place stays, or the mirrored conversation would come twice"""
    path = files(sid)["mirror"]
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(kept, dict):
        kept.update(events=0, calls=0, taken=0, returned=0, seen=0)
        kept.pop("events_id", None)
        kept.pop("pending", None)      # an append into the old files' places (mirror.appended)
        private.write(path, json.dumps(kept) + "\n")


def wait_started(sid):
    end = time.time() + STARTED_WAIT
    while time.time() < end and not (runs.running(sid) or runs.held(sid)):
        time.sleep(0.1)
    return runs.running(sid) or bool(runs.held(sid))


def where(sid):
    """HOST:PATH of the session's run, also when its launch didn't get as far as the marker: from its spec"""
    found = folder_of(sid)
    if found:
        return found
    try:
        given = json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8")).get("dir") or ""
    except (OSError, ValueError, AttributeError):
        return ""
    return given if parse(given) else ""


def stop(sid):
    """Stop asks the host always (#4706). One that can't be reached has the run ended here, so a task doesn't show
    running for good: its mirror ends, and a turn still going there goes on unseen until it ends"""
    host, _ = parse(where(sid))
    try:
        call(host, ["stop", sid])
    except ValueError as e:
        end_here(sid, f"Stopped here only: {e} If the turn still runs on {host}, it goes on there until it ends.")
        return
    # Its card is no one's now: not to be allowed before the mirror hears the turn ended (#4706)
    runs.files(sid)["ask"].unlink(missing_ok=True)


def end_here(sid, message):
    """The run over as far as Tasks is concerned: the mirror ends (SID.stopped, until the next launch), nothing here
    says it runs, and its last turn ended cancelled, with why"""
    private.write(files(sid)["stopped"], message + "\n")
    f = runs.files(sid)
    for k in ("pid", "hold", "ask", "live", "sent"):
        f[k].unlink(missing_ok=True)
    with open(f["events"], "a", encoding="utf-8", opener=private.opener) as out:
        out.write(json.dumps({"type": "nightdrive_end", "status": "cancelled", "message": message,
                              "at": int(time.time() * 1000)}, ensure_ascii=False) + "\n")


# The mirror

def mirror_seen(sid):
    try:
        return int(json.loads(files(sid)["mirror"].read_text(encoding="utf-8")).get("seen") or 0)
    except (OSError, ValueError, AttributeError):
        return 0


def mirror_alive(sid):
    """Whether a mirror holds the session's lock"""
    path = files(sid)["lock"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def ensure_mirror(sid):
    """A mirror that knows of the launch just made: the running one when it has seen it (it acknowledges the remote
    file's time, mirror.py ack), else a new one. A mirror about to end as nothing ran sees the new time first, or ends
    and leaves the lock to a new one"""
    marker = files(sid)["remote"]
    os.utime(marker)
    at = marker.stat().st_mtime_ns
    end = time.time() + 3
    while time.time() < end:
        if not mirror_alive(sid):
            start_mirror(sid)
            return
        if mirror_seen(sid) >= at:
            return
        time.sleep(0.1)


def revive(sid):
    """A mirror again for a run whose mirror ended mid-turn (runs.pid_of finds its pid gone), at most every
    REVIVE_EVERY s"""
    mark = files(sid)["revive"]
    try:
        if time.time() - mark.stat().st_mtime < REVIVE_EVERY:
            return
    except OSError:
        pass
    mark.touch()
    if not mirror_alive(sid):
        start_mirror(sid)


def start_mirror(sid):
    argv = [sys.executable, str(MIRROR), sid]
    env = {k: os.environ[k] for k in MIRROR_ENV if k in os.environ}
    if runs.systemd_here():
        for _ in range(2):      # a mirror that just ended may still hold its unit's name for a moment
            p = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit=nightdrive-mirror-{sid[:8]}",
                                *[f"--setenv={k}={v}" for k, v in env.items()], *argv],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=20)
            if p.returncode == 0:
                return
            time.sleep(0.5)
    subprocess.Popen(argv, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
