"""The session with Apple: two files of icloudpd's and the account's name, in ~/.local/state/nightdrive/photos/icloud/session. Whoever has
them can read the account's iCloud data for some two months, so the folder is the user's alone and no backup takes it (CACHEDIR.TAG).
The password isn't among them: it goes from the terminal or the window to apple.py on its stdin, and nowhere else.

A sign-in is made in a new empty folder, which takes the session's place only once Apple trusts it: one that is refused or given up
leaves the old one as it was, and nothing of an earlier try goes along with the next, which Apple may refuse for it (#6222).

A fetch works on a copy too, as icloudpd empties the files and writes them anew at each request: on a full disk, or when it is killed right
then, the session would be gone. What it has written comes back here once it is seen to be whole."""
import contextlib
import fcntl
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from cloud import conf as states

from . import Stop, remote

# What makes a folder a cache to restic's --exclude-caches (config/backup) and to other backups: bford.info/cachedir
TAG = "Signature: 8a477f597d28d172789f06886806bc55\n# Nightdrive Photos' iCloud session: it opens the account, so no backup is to have it\n"


def top():
    return states.states() / "icloud"


def folder():
    return top() / "session"


def _clear():
    """The folders a sign-in or a fetch was killed in: the session is in them too"""
    for left in top().glob("new-*"):
        if left.is_dir():
            shutil.rmtree(left, True)
        else:
            left.unlink()


def _made():
    """The folder the session goes in, the user's alone and out of the backups before anything is in it"""
    top().mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(top(), 0o700)
    tag = top() / "CACHEDIR.TAG"
    if not tag.exists():
        tag.write_text(TAG)
    return top()


@contextlib.contextmanager
def locked(wait=0.3):
    """One fetch or sign-in at a time. apple.py has the lock too (remote.py), so whoever gets it knows that none is left writing to the session"""
    states.states().mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(states.states() / "icloud.lock", "a") as f:
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > end:
                    raise Stop("busy", "Photos is downloading from iCloud, or signing in to it, already.") from None
                time.sleep(0.02)
        yield f


def account():
    """The Apple account signed in to, None when none is. Whether Apple still takes the session only a fetch tells (auto.py's expired)"""
    try:
        return (folder() / "account").read_text(encoding="utf-8") or None
    except OSError:
        return None


def sign_in(lock, who, password, code):
    """code(what Apple asks) → {"code"} or {"sms": a phone's id}, or None to give up"""
    _made()
    _clear()
    new = tempfile.mkdtemp(dir=top(), prefix="new-")
    try:
        with remote.Talk("signin", new, lock) as talk:
            got = talk.ask({"account": who, "password": password})
            while "ask" in got:
                if (given := code(got["ask"])) is None:
                    raise Stop("signin", "Not signed in.")
                got = talk.ask(given)
        forget()
        os.rename(new, folder())
    finally:
        shutil.rmtree(new, True)


@contextlib.contextmanager
def reading(lock):
    """remote.ICloud over a copy of the session"""
    _made()
    _clear()
    work = Path(tempfile.mkdtemp(dir=top(), prefix="new-"))
    try:
        for p in folder().iterdir():
            shutil.copy2(p, work)
        with remote.ICloud(work, lock) as icloud:
            icloud.keep = lambda: _keep(work)
            yield icloud
    finally:
        shutil.rmtree(work, True)


def _keep(work):
    """What icloudpd has written to its files, each whole or not at all. A disk with no room for it leaves the ones there are"""
    for p in work.iterdir():
        with contextlib.suppress(OSError, ValueError):
            data, at = p.read_bytes(), folder() / p.name
            if p.suffix == ".session":
                json.loads(data)
            if not data or at.exists() and at.read_bytes() == data:
                continue
            fd, part = tempfile.mkstemp(dir=top(), prefix="new-")
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(part, at)
            except BaseException:
                os.unlink(part)
                raise


def forget():
    shutil.rmtree(folder(), True)
    if folder().exists():
        raise Stop("failed", f"The session can't be removed: {folder()}")


def sign_out():
    _clear()
    forget()
