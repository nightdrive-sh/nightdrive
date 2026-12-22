"""Where your notes on messages are kept (mailnotes.py, #5670): a file a note, read and written whole. Apart from
mailnotes.py, which needs notmuch and the rest of Mail, as the Hub's sync uses this too (config/hub/lib/mail_notes_rule.py,
#5672), also on computers and servers without Mail.
"""

import contextlib
import fcntl
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

NOTE_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}")     # a file's name too, so nothing else reaches the disk
LOCK = ".lock"          # hidden, which the Hub's scan leaves alone


def root():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    return Path(data) / "nightdrive" / "mail-notes"


@contextlib.contextmanager
def locked():
    """Held from a note's read to its write, so an edit and a deletion at once don't bring a note back."""
    root().mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(root() / LOCK, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def place(note):
    if not isinstance(note, str) or not NOTE_ID.fullmatch(note):
        raise ValueError(f"{note!r} isn't a note's id: give one as `nightmail note list` has it")
    return root() / f"{note}.json"


def valid(d):
    """Whether d is a note: what it needs, as text, its times readable."""
    if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d[k] for k in ("id", "message", "text", "created",
                                                                                      "updated")):
        return False
    try:
        return bool(NOTE_ID.fullmatch(d["id"])) and all(
            # astimezone: a time at the end of the calendar reads, but can't be shown in this computer's zone
            datetime.fromisoformat(d[k]).tzinfo and datetime.fromisoformat(d[k]).astimezone() for k in ("created", "updated"))
    except (ValueError, OverflowError):
        return False


def parse(data, note):
    """The note in a file's bytes, or None where they aren't the note of that id (cut off, edited by hand)."""
    try:
        d = json.loads(data.decode("utf-8"))
        # Half a character ("\ud800") reads as JSON but can't be written again: one such note, from the Hub as well,
        # would leave Mail without the whole list
        dump(d).encode("utf-8")
    except (ValueError, RecursionError):
        return None
    return d if valid(d) and d["id"] == note else None


def read(path):
    """The note in a file, or None where it isn't one."""
    try:
        return parse(path.read_bytes(), path.stem)
    except OSError:
        return None


def dump(note):
    """A note's file, as text"""
    return json.dumps(note, ensure_ascii=False, indent=2) + "\n"


def write(note):
    """The whole file or none of it: written beside and moved in place. mkstemp makes it mode 600."""
    fd, tmp = tempfile.mkstemp(dir=root(), prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(dump(note))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, place(note["id"]))
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def every():
    """All notes, oldest first. A file that can't be read is left where it is and out of the list."""
    if not root().is_dir():
        return []
    found = (read(p) for p in root().glob("*.json") if NOTE_ID.fullmatch(p.stem))
    return sorted((n for n in found if n), key=lambda n: (datetime.fromisoformat(n["created"]), n["id"]))
