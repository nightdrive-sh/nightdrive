"""One message has one draft, also when Mail doesn't hear what came of a save (#5049).

The writing window names each copy before it is made (new_id, app/AutoSave.qml), and a save, a send or throwing away is
given the ones it has had no answer of (copies: [{id, auto}]) beside the last it knows of (draft_id): after Quickshell's
reload, or with Mail killed, each of them may be in Drafts or not, and all of them go.

Such a copy may still be on its way. A reload kills compose.py, but the `notmuch insert` it had started goes on by
itself, so the lock on Drafts is handed to that too (held): whoever comes next waits until the copy is there to be
found."""

import contextlib
import fcntl
import os
import time

LOCK = "~/.local/state/nightdrive/mail-drafts.lock"
WAIT = 60           # seconds at most: a filing that hangs must not keep the next save from being made

_held = []


@contextlib.contextmanager
def alone():
    """Drafts to this process alone, once what was being filed there is in. Without the lock (a full disk, a filing that
    hangs) it goes on all the same: a draft too many is better than one not saved."""
    fd = None
    try:
        lock = os.path.expanduser(LOCK)
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        pass
    try:
        if fd is not None and locked(fd):
            _held.append(fd)
        yield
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


def copies(f):
    """The ids of the message's copies that may be in Drafts, oldest first."""
    ids = [f.get("draft_id")] + [c.get("id") for c in f.get("copies") or []]
    return list(dict.fromkeys(i for i in ids if i))
