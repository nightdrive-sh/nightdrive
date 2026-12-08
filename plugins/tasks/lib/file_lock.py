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


def _flock(path, until):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    while True:
        try:
            # Asked again and again, not waited for: LOCK_EX alone has no time limit
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except BlockingIOError:
            if time.monotonic() >= until:
                os.close(fd)
                raise Busy("Another program has been changing the tasks for too long: nothing was changed. Try again.") \
                    from None
            time.sleep(POLL_S)
        except BaseException:
            os.close(fd)
            raise


@contextlib.contextmanager
def hold(path):
    with _guard:
        held = _locks.setdefault(str(path), _Held())
    until = time.monotonic() + WAIT_S
    if not held.mine.acquire(timeout=WAIT_S):
        raise Busy("The tasks have been changing for too long: nothing was changed. Try again.")
    try:
        if not held.depth:
            held.fd = _flock(path, until)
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
