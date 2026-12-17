#!/usr/bin/env python3
"""A lock on a file, one holder at a time across processes: store.locked() is the tasks' (#4691).

Taken again by the thread that has it, it is only counted, so a change may be made of others that lock for themselves
(began.py's of track.unready). A child process is another process: none that writes the tasks may be waited for while
it is held. The kernel lets go of a dead holder's, so nothing is left to clean up.
"""

import contextlib
import fcntl
import os
import threading
import time

WAIT_S = 30         # far longer than any change takes: past it the holder is stopped (a ^Z), not slow
POLL_S = 0.01

_guard = threading.Lock()
_locks = {}         # path -> _Held


class Busy(ValueError):
    """Not had in time. A ValueError, so every command says it as its other refusals"""


class _Held:
    def __init__(self):
        self.mine = threading.RLock()   # which thread of this process: a flock doesn't tell them apart
        self.fd, self.depth = None, 0


def _flock(path, until, busy):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    while True:
        try:
            # Asked again and again, not waited for: LOCK_EX alone has no time limit
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            if time.monotonic() >= until:
                os.close(fd)
                raise Busy(busy) from None
            time.sleep(POLL_S)
        except BaseException:
            os.close(fd)
            raise


def take(path, wait):
    """path's lock for as long as this process lives (a build or an action running: held_elsewhere tells the others),
    or Busy after wait seconds: another's probe has it for an instant. Its fd isn't passed on to a child, which may
    leave a daemon behind"""
    return _flock(path, time.monotonic() + wait, f"{path.name} is held by another process.")


def held_elsewhere(path):
    """Whether another process holds path's lock now (a land, a build running), without waiting: False when it can be
    had, when this process holds it, or there is no such file"""
    with _guard:
        mine = _locks.get(str(path))
        if mine and mine.depth:
            return False
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return False
    try:
        # Shared: two probes at once don't see each other as the holder, and the holder's LOCK_EX waits a moment
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(fd)        # and with it the flock, had it been had


BUSY = "Another program has been changing the tasks for too long: nothing was changed. Try again."


@contextlib.contextmanager
def hold(path, wait=WAIT_S, busy=BUSY):
    """wait: seconds before Busy(busy); a landing's repo lock waits longer than a file's change (land_lock.py)"""
    with _guard:
        held = _locks.setdefault(str(path), _Held())
    until = time.monotonic() + wait
    if not held.mine.acquire(timeout=wait):
        raise Busy(busy)
    try:
        if not held.depth:
            held.fd = _flock(path, until, busy)
        held.depth += 1
        try:
            yield
        finally:
            held.depth -= 1
            if not held.depth:
                os.close(held.fd)       # closing drops the flock
                held.fd = None
    finally:
        held.mine.release()
