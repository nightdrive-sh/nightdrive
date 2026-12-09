#!/usr/bin/env python3
"""The runs folder kept small and private (#4707): its files were never removed, 2.5 GB in one user's, and the window
reads each session's every 2 s. Once a day, after a turn is launched (maybe), in a process of its own:
- each idle session's SID.jsonl cut to its last turn once past turn.KEEP_BYTES (keep_last_turn, as each new turn
  does too): what reads it wants only that, and the conversation is Claude Code's transcript. Not a run on another computer: its mirror
  appends to its copy whenever the host has more, and the mirror isn't stopped for this
- an orphan's files away: a task's session (number > 0) whose task is in no list, the trash nor an undo's snapshot,
  and that nothing touched for ORPHAN_DAYS. A task's session that is still there, even trashed, keeps them: it may
  go on (its settings say where its conversation is). A project manager's and an app's conversation (number 0) too
- the folder narrowed to 0700, as one made before #4707 was the umask's
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time

import private
import remote
import runs
import store
import turn

STAMP = ".pruned"           # in the runs folder: its mtime is the last prune
EVERY = 86400               # s
ORPHAN_DAYS = 30            # as long as the trash keeps a task (store.KEEP_TRASH)
# Any session id a task names (its session, an Ask set aside, X-NIGHTDRIVE-ASKED, one outside Tasks): a UUID
SESSION_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


def maybe():
    """A prune once a day, in the background: a launch never waits for it. The first time only marks the day, so a
    new runs folder (a test's) is never pruned under it"""
    stamp = runs.RUNS / STAMP
    try:
        if time.time() - stamp.stat().st_mtime < EVERY:
            return False
    except FileNotFoundError:
        private.write(stamp, "")
        return False
    except OSError:
        return False
    private.write(stamp, "")        # marked first: two launches at once start one prune
    subprocess.Popen([sys.executable, __file__], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def referenced():
    """The session ids the tasks name: in every list, the quick tasks, the trash and the undo snapshots (an undo
    brings a deleted task back)"""
    found = set()
    for top in (store.DATA, store.TRASH, store.UNDO):
        for dirpath, _, names in os.walk(top):
            for name in names:
                try:
                    with open(os.path.join(dirpath, name), encoding="utf-8", errors="replace") as f:
                        found.update(SESSION_ID.findall(f.read()))
                except OSError:
                    continue
    return found


def sessions():
    """{sid: [its files and folders]} in the runs folder"""
    out = {}
    for p in runs.RUNS.iterdir():
        sid = p.name.split(".")[0]
        if sid:
            out.setdefault(sid, []).append(p)
    return out


def newest(paths):
    at = 0.0
    for p in paths:
        try:
            at = max(at, p.stat().st_mtime)
        except OSError:
            pass
    return at


def number(sid):
    try:
        return int(json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8")).get("number") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def busy(sid):
    """Running, held for its background commands, or its mirror at work: its files are being written"""
    return runs.running(sid) or runs.held(sid) or (runs.remote_run(sid) and remote.mirror_alive(sid))


def remove(paths):
    for p in paths:
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        except OSError:
            pass


def cut(sid):
    """SID.jsonl to its last turn, its mtime kept (an orphan's age, the window's changed_at); whether it was cut"""
    ev = runs.files(sid)["events"]
    if runs.remote_run(sid) or not ev.exists():
        return False
    with turn.events_lock(ev):
        if busy(sid):               # a turn began meanwhile: its own begin cuts it
            return False
        try:
            was = ev.stat()
        except OSError:
            return False
        turn.keep_last_turn(ev, turn.keep_bytes(os.environ))
        try:
            if ev.stat().st_size >= was.st_size:
                return False
            os.utime(ev, ns=(was.st_atime_ns, was.st_mtime_ns))
        except OSError:
            return False
    return True


def run(now=None):
    """One prune; returns {trimmed, removed}: the sessions cut to their last turn, and those whose files went"""
    if not runs.RUNS.is_dir():
        return {"trimmed": [], "removed": []}
    runs.ensure()
    now = time.time() if now is None else now
    refs = referenced()
    # Removed only when the tasks were read, and the tasks folder is this runs folder's: one named alone (a test's,
    # with the real state folder) or not there (a mount not up) would make every session an orphan
    sure = bool(refs) and store.DATA.is_dir() and not (os.environ.get("NIGHTDRIVE_TASKS_DIR")
                                                       and not os.environ.get("XDG_STATE_HOME"))
    trimmed, removed = [], []
    for sid, paths in sessions().items():
        if busy(sid):
            continue
        if sure and number(sid) > 0 and sid not in refs and now - newest(paths) > ORPHAN_DAYS * 86400:
            remove(paths)
            removed.append(sid)
            continue
        if cut(sid):
            trimmed.append(sid)
    return {"trimmed": trimmed, "removed": removed}


if __name__ == "__main__":
    private.umask()
    run()
