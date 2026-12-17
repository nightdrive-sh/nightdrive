#!/usr/bin/env python3
"""Keep it or it goes back: after a change that could leave the user without a usable screen or network (a display's
scale or resolution, the network off), Nightdrive's confirmation card asks whether to keep it, as a display settings
dialog does. Enter keeps it; Esc, no answer in time, or a card that can't be shown put it back by running the revert
command. (MCP 13, Dashboard #1774; `display … --keep` and `network … --keep` call it, Claude's act tools in
config/mcp/tools/sound-display.json pass --keep.)

    keep.py --title TEXT [--field LABEL VALUE]... [--seconds N] [--with JSON] [--kept JSON] -- REVERT ARGV...

--kept's JSON array is a command run once the user keeps it (`display` makes the new value last past a restart only
then, #1887): the change is on trial until then, and what a hard restart on a black screen finds is the old one.

The question waits in a systemd unit of its own (a process of its own session where there is no user manager):
whatever happens to the caller (Claude's call cancelled, Ask Claude's or a Tasks run's unit stopped, whose
KillMode=mixed SIGKILLs everything left in its cgroup, the terminal closed), the change still goes back unless the user
keeps it (#4733). The watcher stopped itself (SIGTERM, SIGHUP), or its question failing in any way, puts it back too;
one killed outright is noticed by the caller, which puts it back itself. They talk through a folder in
XDG_RUNTIME_DIR: the watcher holds a lock there while it lives and leaves its answer in it. The caller prints
{"kept": true} or {"kept": false, "reason": …}, after the fields of --with's object (what the change did); exit 1
only when going back failed (stderr says so).
"""

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import confirm  # noqa: E402  (after the path above)
from run import ToolError  # noqa: E402

SECONDS = 20        # to answer: long enough to find the key, short enough to wait out on a black screen
SETTLE = 1.5        # seconds before asking: a scale change reloads Hyprland, and the card should land on the new screen
REVERT_TIMEOUT = 30
START_WAIT = 15     # seconds for the watcher to take its lock before the caller puts the change back itself
POLL = 0.1          # seconds between the caller's looks at the folder
STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
SELF = [sys.executable, str(Path(__file__).resolve())]   # the watcher's command (a test runs a stand-in)
# A unit's own variables: carried into the watcher's unit they would name the caller's
UNIT_OWN = {"INVOCATION_ID", "JOURNAL_STREAM", "SYSTEMD_EXEC_PID", "MANAGERPID", "MAINPID", "NOTIFY_SOCKET",
            "LISTEN_PID", "LISTEN_FDS", "LISTEN_FDNAMES", "WATCHDOG_PID", "WATCHDOG_USEC", "MEMORY_PRESSURE_WATCH",
            "MEMORY_PRESSURE_WRITE", "CREDENTIALS_DIRECTORY", "RUNTIME_DIRECTORY", "STATE_DIRECTORY"}
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class Stopped(BaseException):
    """The watcher was told to stop (its unit stopped, a logout): a BaseException, so no `except Exception` on the
    way (confirm's) takes it for the card's own failure."""


class Question:
    """What confirm.card() reads from a tool: the card's title, the area it names, and the rows as arguments."""

    def __init__(self, title, fields):
        self.name, self.area = "keep", "sound-display"
        props = {f"f{i}": {"type": "string", "title": label} for i, (label, _) in enumerate(fields)}
        self.spec = {"title": title, "inputSchema": {"type": "object", "properties": props}}
        self.arguments = {f"f{i}": value for i, (_, value) in enumerate(fields)}


def parse(args):
    title, fields, seconds, extra, kept = None, [], SECONDS, {}, None
    while args and args[0] != "--":
        flag = args.pop(0)
        if flag == "--title" and args:
            title = args.pop(0)
        elif flag == "--field" and len(args) >= 2:
            fields.append((args.pop(0), args.pop(0)))
        elif flag == "--seconds" and args:
            seconds = int(args.pop(0))
        elif flag == "--with" and args:
            extra = json.loads(args.pop(0))
        elif flag == "--kept" and args:
            kept = json.loads(args.pop(0))
            if not isinstance(kept, list) or not kept or not all(isinstance(a, str) for a in kept):
                sys.exit("keep.py: --kept takes a JSON array of strings, the command")
        else:
            sys.exit(f"keep.py: unknown or incomplete {flag} (see its docstring)")
    revert = args[1:]
    if not title or not revert:
        sys.exit("usage: keep.py --title TEXT [--field LABEL VALUE]... [--seconds N] [--with JSON] [--kept JSON] -- "
                 "REVERT ARGV...")
    return title, fields, seconds, extra, kept, revert


def attempt(argv):
    """A command's failure in words, or None when it ran."""
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=REVERT_TIMEOUT)
        return done.returncode != 0 and (done.stderr.strip() or f"exit {done.returncode}") or None
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)


def stop(_signum, _frame):
    raise Stopped()


def hold(path):
    """An open file locked for good, or None when another holds it."""
    f = open(path, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def put(folder, name, text):
    tmp = folder / f"{name}.tmp"
    tmp.write_text(text)
    tmp.replace(folder / name)


def decide(title, fields, seconds):
    """Kept, and why not. Anything but the user's Keep is a No: a stop, a card that failed in a way nobody foresaw."""
    for s in STOP_SIGNALS:
        signal.signal(s, stop)
    try:
        time.sleep(SETTLE)
        # The card's own words are an act tool's (Allow, "Denied in 20 s"): this row says what they mean here
        question = Question(title, fields + [("Otherwise", "It goes back as it was")])
        kept = confirm.ask(question, question.arguments, timeout=seconds)
        return bool(kept), "" if kept else "the user chose not to keep it"
    except ToolError as e:
        # The card's message is written for an act tool ("… wasn't run: …. Ask them …"): its first sentence is why
        return False, str(e).replace("keep wasn't run: ", "").split(". ")[0]
    except Stopped:
        return False, "the question was stopped before the user answered"
    except Exception as e:  # noqa: BLE001  (a change left in place is worse than any of them)
        return False, f"the question failed ({type(e).__name__}: {e})"
    finally:
        # Decided: a stop from now on waits for the revert (or the kept command) to finish
        for s in STOP_SIGNALS:
            signal.signal(s, signal.SIG_IGN)


def watch(folder, title, fields, seconds, _extra, kept_cmd, revert):
    """The detached half: ask, and go back unless kept. Its answer is the folder's `answer`; its lock, taken
    before the lock file has its name, tells the caller it lives."""
    folder = Path(folder)
    if not claim(folder):
        # The caller gave up on it (too slow to start, interrupted) and went back itself, or is going back: asking
        # now could keep what it has already reported as gone back. Going back again does no harm.
        attempt(revert)
        return
    lock = hold(folder / "watching.new")
    if lock:
        lock.write(str(os.getpid()))
        lock.flush()
        os.replace(folder / "watching.new", folder / "watching")
    kept, reason = decide(title, fields, seconds)
    if kept:
        # Here, not in the caller: a call cancelled meanwhile still keeps what the user kept
        answer = {"kept": True}
        failed = kept_cmd and attempt(kept_cmd)
        if failed:
            answer["keep_failed"] = failed
    else:
        failed = attempt(revert)
        answer = {"kept": False, "reason": reason}
        if failed:
            answer["revert_failed"] = failed
    try:
        put(folder, "answer", json.dumps(answer))
        # The caller gone (its lock free): nobody will read it or tidy up
        if hold(folder / "caller"):
            shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        pass   # the folder is gone with the caller: the change went back all the same


def in_unit(cmd):
    """Start cmd as a transient user unit, out of the caller's cgroup (as plugins/tasks/lib/due.py). systemd-run is
    waited for: it returns once the unit is there. False when there is no user manager to ask."""
    if not shutil.which("systemd-run") or not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    # The unit starts from the user manager's environment: the caller's is what the card and the revert need
    # (Hyprland's instance, Wayland, the Ask conversation). A value systemd would refuse is left out.
    env = [f"--setenv={k}={v}" for k, v in os.environ.items()
           if k not in UNIT_OWN and ENV_NAME.fullmatch(k) and v.isprintable()]
    try:
        return subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "--description=Nightdrive keep "
                               # The arguments as they are: systemd would expand a $VAR in a title or a revert's SSID
                               "question", "--expand-environment=no", *env, "--", *cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except subprocess.TimeoutExpired:
        return True    # started, probably; if not, the caller sees no lock and puts the change back itself
    except OSError:
        return False


def detach(cmd):
    if not in_unit(cmd):
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def claim(folder):
    """The question's one owner: the watcher once it starts, or the caller that gives up on a watcher not yet there.
    mkdir is atomic, so they can't both own it; a folder gone (the caller's) is the caller's."""
    try:
        (folder / "claimed").mkdir()
        return True
    except OSError:
        return False


def alive(folder):
    """True while the watcher holds its lock, None before it has taken one."""
    if not (folder / "watching").exists():
        return None
    f = hold(folder / "watching")
    if f:
        f.close()
        return False
    return True


def read_answer(folder):
    try:
        return json.loads((folder / "answer").read_text())
    except (OSError, ValueError):
        return None


def await_answer(folder):
    """The watcher's answer, or None when it ended (or never started) without one: then the caller owns the question
    (claim), and no watcher starting late asks it."""
    started = time.monotonic()
    while True:
        answer = read_answer(folder)
        if answer is not None:
            return answer
        state = alive(folder)
        if state is False:
            return read_answer(folder)   # written just before it went
        # Not started in time: ours, unless it has just claimed it; one that claimed and never locked, after twice that
        if state is None and time.monotonic() - started > START_WAIT and (
                claim(folder) or time.monotonic() - started > 2 * START_WAIT):
            return None
        time.sleep(POLL)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--watch"] and len(args) > 1:
        watch(args[1], *parse(args[2:]))
        return
    parsed = parse(list(args))   # a usage error now, not in the detached half
    extra, revert = parsed[3], parsed[5]
    folder = Path(tempfile.mkdtemp(prefix="nightdrive-keep-", dir=os.environ.get("XDG_RUNTIME_DIR") or None))
    mine = hold(folder / "caller")   # held while this waits: the watcher tidies up only after a caller that's gone
    try:
        detach([*SELF, "--watch", str(folder), *args])
        answer = await_answer(folder)
    except BaseException:
        # Interrupted (Ctrl+C) before an answer: a watcher already there goes on and tidies up after us; one not yet
        # started finds the question claimed and goes back, and so does this
        if claim(folder):
            attempt(revert)
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        if mine:
            mine.close()
    shutil.rmtree(folder, ignore_errors=True)
    if answer is None:
        # The watcher killed outright (SIGKILL, out of memory) or never started: the change mustn't stay unasked
        answer = {"kept": False, "reason": "the keep question ended without an answer"}
        failed = attempt(revert)
        if failed:
            answer["revert_failed"] = failed
    print(json.dumps({**extra, **answer}))
    if answer.get("revert_failed"):
        sys.exit(f"Going back failed: {answer['revert_failed']}")


if __name__ == "__main__":
    main()
