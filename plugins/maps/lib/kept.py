"""The copies of the sources' answers (traffic.py's, chargesources.py's) on the disk: read by whoever asks here, renewed by one at a time."""
import contextlib
import fcntl
import json
import time


def read(path, form):
    """A copy, or None: there is none, it is broken, or it is of another format"""
    try:
        d = json.loads(path.read_text())
        return d if d["format"] == form else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fresh(when, age):
    return 0 <= time.time() - when < age


@contextlib.contextmanager
def locked(path):
    """One process asks at a time; the next finds it done. On a disk that can't be written each asks for itself"""
    f = None
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        f = open(path.with_suffix(".lock"), "a")
        fcntl.flock(f, fcntl.LOCK_EX)
    try:
        yield
    finally:
        if f:
            f.close()


def write(path, data):
    """A full disk costs the copy, not the answer (as fetch.py)"""
    part = path.with_suffix(".part")
    with contextlib.suppress(OSError):
        part.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        part.replace(path)
