"""Notes on the signal bus (docs/signals.md, signals.json, Dashboard #3770): note.created, note.renamed, note.moved and
note.trashed from notes.py's changes (the window, a terminal and Claude's tools all run it), and note.saved once a
note has been left alone for QUIET seconds.

The window saves 800 ms after the last key, so a save is no news: note.saved waits until the saving stops. Each save
writes its time to a small file in the runtime dir, and one waiter per note (a process of its own, started by the
first save) sleeps until QUIET has passed since the latest, then sends once. The broker's coalesce_ms can't do this:
it is for states, and passes the first value at once.

Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails. Kept to
the standard library: Notes works without the rest of Nightdrive.
"""

import contextlib
import fcntl
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

SRC = "notes"
QUIET = 30            # s without a save before note.saved (#3770)
FIELD_MAX = 300       # characters of a title in a signal
UNTITLED = "Untitled"  # notes.py's new note's file name until refile names it


def runtime_dir():
    """$XDG_RUNTIME_DIR/nightdrive, or None without it: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return Path(base) / "nightdrive" if base else None


def pending_path():
    return runtime_dir() / "notes-saved.json"   # {note id: {"at": time of the last save, "by", "pid": its waiter}}


def by():
    """Who made the change: Claude's tools run the command with NIGHTDRIVE_MCP set (config/mcp), else the user"""
    return "claude" if os.environ.get("NIGHTDRIVE_MCP") else "user"


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    if runtime_dir() is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), str(runtime_dir() / "emit.sock"))
        return True
    except OSError:
        return False
    finally:
        s.close()


def data_of(note, who, **extra):
    """{note, name, folder, by}: note is its id (the path in ~/Notes, with .md: Travel/Plan.md), name its title"""
    return {"note": note["id"], "name": (note.get("title") or "")[:FIELD_MAX], "folder": note.get("folder", ""),
            "by": who, **extra}


def change(topic, note, **extra):
    return send(topic, data_of(note, by(), **extra), key=note["id"])


def base(nid):
    """A note id's file name without its folder and .md: the title a file named after its title had"""
    name = nid.rpartition("/")[2]
    return name[:-3] if name.endswith(".md") else name


def after(command, result):
    """The signal a notes.py command's result sends, if any: called once the change is made"""
    if command == "create" and not base(result["id"]).startswith(UNTITLED):
        change("note.created", result)
    elif command == "refile" and result.get("renamed"):
        # The window's new note gets its name from its heading on leaving it: that is when it is made, as far as
        # anyone cares (an empty one is discarded, and never was)
        if base(result["old_id"]).startswith(UNTITLED):
            change("note.created", result)
        else:
            change("note.renamed", result, was=base(result["old_id"]))
    elif command == "rename" and result.get("renamed"):
        head = (result.get("old_head") or "").lstrip("#").strip()
        change("note.renamed", result, was=head or base(result["old_id"]))
    elif command == "move" and result.get("moved"):
        change("note.moved", result, was=result.get("old_folder", ""))
    elif command == "discard" and not base(result["id"]).startswith(UNTITLED):
        # A note made with its title (notes new TITLE) was told as created at once: one the window then left empty
        # and deleted goes as trashed, or a rule would know of a note that isn't there (#4787)
        change("note.trashed", {"id": result["id"], "title": base(result["id"]),
                                "folder": result["id"].rpartition("/")[0]}, discarded=True)
    elif command == "trash":
        change("note.trashed", {"id": result["id"], "title": result.get("title"),
                                "folder": result["id"].rpartition("/")[0]})
    elif command in ("write", "append"):
        saved(result)


@contextlib.contextmanager
def pending(make=True):
    """The pending saves, read and written under a lock: a save and its waiter both change the file. Only a save
    makes it: for a waiter whose runtime dir is gone (a logout, a test's) this gives None instead."""
    if runtime_dir() is None:   # only a waiter gets here then: its session is gone
        yield None
        return
    path = pending_path()
    try:
        if make:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        f = open(path, "a+" if make else "r+", encoding="utf-8")
    except OSError:
        if make:
            raise
        yield None
        return
    with f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            state = json.loads(f.read() or "{}")
        except ValueError:
            state = {}
        yield state
        f.seek(0)
        f.truncate()
        f.write(json.dumps(state))


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def saved(note):
    """A save: its time noted, and a waiter started for the note unless one is already waiting"""
    if runtime_dir() is None:
        return
    with pending() as state:
        entry = state.get(note["id"]) or {}
        entry.update(at=time.time(), by=by(), name=note.get("title") or "", folder=note.get("folder", ""))
        if not alive(entry.get("pid")):
            p = subprocess.Popen([sys.executable, "-I", __file__, "wait", note["id"]], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            entry["pid"] = p.pid
        state[note["id"]] = entry


def wait(nid, quiet=QUIET, sleep=time.sleep):
    """The waiter: sleeps until quiet seconds have passed since the note's latest save, then sends note.saved"""
    while True:
        with pending(make=False) as state:
            entry = (state or {}).get(nid)
            if entry is None:
                return
            left = entry["at"] + quiet - time.time()
            if left <= 0:
                del state[nid]
        if left <= 0:
            note = {"id": nid, "title": entry.get("name"), "folder": entry.get("folder", "")}
            send("note.saved", data_of(note, entry.get("by", "user")), key=nid)
            return
        sleep(left)


if __name__ == "__main__" and sys.argv[1:2] == ["wait"] and len(sys.argv) == 3:
    wait(sys.argv[2], float(os.environ.get("NIGHTDRIVE_NOTES_QUIET") or QUIET))
