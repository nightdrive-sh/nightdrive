#!/usr/bin/env python3
"""Files only their user may read (#4707): a run's files hold its conversation, the task's notes, the mail the user
gave it and the MCP servers' tokens, and a computer may have other users (a shared host most of all). Folders are
0700 and files 0600 whatever the umask; a folder made before is narrowed when it is next used.

Standard library and Python 3.9 only: bundled for another computer with turn.py (remote.BUNDLE)."""

import os
import secrets
from pathlib import Path

UMASK = 0o077
USER = None             # the umask before umask() made it private: what a child that works for the user gets


def umask():
    """This process's own files private from now on; returns the umask before, for a child that should keep the
    user's (Claude, and what it makes in their project)"""
    global USER
    was = os.umask(UMASK)
    USER = was if USER is None else USER
    return USER


def user_umask():
    """The user's umask, for a child that makes their files (Popen's umask=): the one before umask(), or the
    current one when it was never changed"""
    if USER is not None:
        return USER
    now = os.umask(0o022)
    os.umask(now)
    return now


def folder(path):
    """path made 0700 (its parents as the umask has them), or narrowed to it when it was there already"""
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        if path.stat().st_mode & 0o077:
            os.chmod(path, 0o700)
    except OSError:
        pass        # not ours to change (a test's shared folder): what is written in it is still 0600
    return path


def write(path, text):
    """text in path, 0600, whole at once (a hidden temporary name, renamed)"""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return path


def opener(path, flags):
    """For open(…, opener=private.opener): a file it makes is 0600 (an append, a lock)"""
    return os.open(path, flags, 0o600)
