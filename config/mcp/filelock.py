#!/usr/bin/env python3
"""One writer at a time for a file that many processes read, change and write back whole (#4734): Access's and the
allowed-for-good files have a writer in every Claude session's MCP server, the Access window, the launcher, Welcome
and the CLI. Each writes atomically (a temporary file renamed over it), but two that read before either wrote would
each write their own change over the other's: an allowed key forgotten comes back, a No is lost. Holding this lock
from the read to the rename makes the second wait and read what the first wrote.

The lock is a file of its own beside the data (.NAME.lock), as the data file is replaced on every write and a lock on
it would be on the old one. flock goes with the process: one that dies holding it lets go.
"""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path


def lock_path(path):
    path = Path(path)
    return path.with_name(f".{path.name}.lock")


@contextmanager
def held(path):
    """Hold the lock of `path` (the data file) for the block."""
    lock = lock_path(path)
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)   # closing lets the lock go
