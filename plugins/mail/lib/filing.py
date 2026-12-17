"""One message has one draft, also when Mail doesn't hear what came of a save (#5049).

The writing window names each copy before it is made (new_id, app/AutoSave.qml), and a save, a send or throwing away is
given the ones it has had no answer of (copies: [{id, auto}]) beside the last it knows of (draft_id): after Quickshell's
reload, or with Mail killed, each of them may be in Drafts or not, and all of them go.

A save begun is also finished: a reload kills the command it waits for, so the save goes on in a process apart from that
(apart). Such a copy may thus still be on its way, so there is a lock on Drafts (alone): whoever comes next waits until it
is there to be found. The `notmuch insert` holds it too (held), should the save's own process be killed."""

import contextlib
import fcntl
import os
import sys
import time

LOCK = "~/.local/state/nightdrive/mail-drafts.lock"
WAIT = 60           # seconds at most: a filing that hangs must not keep the next save from being made

_held = []


@contextlib.contextmanager
def alone():
    """Drafts to this process alone, once what was being filed there is in. Without the lock (a full disk, a filing that
    hangs) it goes on all the same: a draft too many is better than one not saved. Gives whether it got the lock: if not,
    a copy not found may still come."""
    fd, got = None, False
    try:
        lock = os.path.expanduser(LOCK)
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        pass
    try:
        if fd is not None and locked(fd):
            _held.append(fd)
            got = True
        yield got
    finally:
        if fd in _held:
            _held.remove(fd)
        if fd is not None:
            os.close(fd)


def locked(fd):
    end = time.monotonic() + WAIT
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic() > end:
                return False
            time.sleep(0.05)
        except OSError:
            return False


def held():
    """subprocess's pass_fds for the command that files a copy: it holds the lock for as long as it runs."""
    return tuple(_held)


def apart():
    """The rest of this command in a process and session of its own, which ends what it has begun when this one is killed.
    It has the same output, and this one waits for it, so the window notices nothing."""
    sys.stdout.flush()
    child = os.fork()
    if child:
        os._exit(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) & 255)
    os.setsid()


def copies(f):
    """The ids of the message's copies that may be in Drafts, oldest first."""
    ids = [f.get("draft_id")] + [c.get("id") for c in f.get("copies") or []]
    return list(dict.fromkeys(i for i in ids if i))
