"""Nightdrive Inbox's messages on disk (#3132): one folder per message, so any session of any project, on either Claude
account, and any app can leave one without a server running.

    ~/.local/share/nightdrive/inbox/<id>/message.json      the message (below)
    ~/.local/share/nightdrive/inbox/<id>/<attachment>      its files, copied in, so they outlive /tmp and the project
    ~/.local/share/nightdrive/inbox/<id>/history/<n>.json  the message before update n, for its undo (revert)

message.json: {v, id, title, body, at, updated, read, archived_at, host, from, task, made,
attachments: [{name, type, size}], actions: [...]}
(actions.py says what an action is, sender.py what from is; made: the number of the task made from it in Nightdrive
Tasks, #3955, absent until then; host: the computer it was left on). at and updated are ISO 8601 with the offset; read
and archived_at are the time it was read or archived, or null. A loaded message has `archived` (a bool) from
archived_at. Every write goes through a temporary file and a rename under one lock, so the window, the command and
Claude's tools can work on the same message at once without one write eating another's.

Archiving is a field, not a move (#3513): the Hub syncs the folder, and a move would be a deletion and a new message
there, every attachment sent again. An inbox from before had archive/<id>/: migrate() brings those back in their place.
The Hub's merge of two computers' edits is hub_merge.py's.
"""
import contextlib
import copy
import fcntl
import json
import os
import re
import secrets
import shutil
import socket
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from hub_merge import MARKS

VERSION = 1
ARCHIVE = "archive"     # before #3513: archived messages' folder, now only migrate() reads it
HISTORY = "history"
MESSAGE = "message.json"
ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")   # 20261119-095210-a3f1: sorts by time, unique enough per second


class InboxError(Exception):
    """A request the inbox can't do, with the reason for a reader (the CLI prints it, Claude reads it)."""


def root():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    return Path(data) / "nightdrive" / "inbox"


def host():
    """This computer's short name: which one a message was left on (the Hub brings every computer's, #3513)."""
    # NIGHTDRIVE_HOST: the Hub's Ask Claude names its copy "hub" (config/hub/ask, #4421)
    return os.environ.get("NIGHTDRIVE_HOST") or socket.gethostname().split(".")[0] or "this computer"


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


_held = threading.local()     # {inbox folder: depth} of the locks this thread has


@contextlib.contextmanager
def locked():
    """One writer at a time, across processes: a message is read, changed and written whole. Taken again by the thread
    that has it, it is only counted: the Hub's sync holds it over a write (Rule.locked, #4678), inside which the rule's
    own relink and migrate() take it too, and a second flock of the same file in one process would wait for itself."""
    base = root()
    depth = _held.__dict__.setdefault("depth", {})
    key = str(base)
    if depth.get(key):
        depth[key] += 1
        try:
            yield base
        finally:
            depth[key] -= 1
        return
    base.mkdir(parents=True, exist_ok=True)
    with open(base / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        depth[key] = 1
        try:
            yield base
        finally:
            depth[key] = 0


def write_json(path, data):
    """Atomically: a reader sees the old file or the new one, never half of one."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def new_id(base):
    while True:
        mid = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
        if not (base / mid).exists():
            return mid


def migrate():
    """An inbox from before #3513 to the Hub's shape, once: archive/<id>/ back to <id>/ with archived_at (its last
    change, the best guess of when), and host on every message (this computer: they were all left here). Cheap when
    there is nothing to do, so every reader may call it."""
    base = root()
    old = base / ARCHIVE
    marker = base / ".v2"
    if marker.exists() and not old.exists():
        return
    with locked():
        if old.is_dir():
            for p in list(old.iterdir()):
                if not ID.match(p.name) or not (p / MESSAGE).is_file() or (base / p.name).exists():
                    continue        # not a message, or one by its id is in the inbox already: left for a person
                try:
                    msg = json.loads((p / MESSAGE).read_text())
                except (OSError, ValueError):
                    continue
                msg["archived_at"] = msg.get("archived_at") or msg.get("updated") or msg.get("at") or now_iso()
                write_json(p / MESSAGE, msg)
                os.rename(p, base / p.name)
            with contextlib.suppress(OSError):
                old.rmdir()         # only when every one went
        for p in base.iterdir():
            if not ID.match(p.name) or not (p / MESSAGE).is_file():
                continue
            try:
                msg = json.loads((p / MESSAGE).read_text())
            except (OSError, ValueError):
                continue
            if not msg.get("host"):
                msg["host"] = host()
                write_json(p / MESSAGE, msg)
        marker.touch()


def folder(mid, archived=None):
    """The message's folder, when it is there and in the inbox (archived=False), the archive (True) or either (None)."""
    path = root() / mid
    if not ID.match(mid) or not (path / MESSAGE).is_file():
        return None
    if archived is not None:
        try:
            if load(path)["archived"] != archived:
                return None
        except InboxError:
            return None
    return path


def load(path):
    try:
        msg = json.loads((path / MESSAGE).read_text())
    except (OSError, ValueError) as e:
        raise InboxError(f"message {path.name} can't be read: {e}")
    msg["archived"] = bool(msg.get("archived_at"))
    return msg


def save(path, msg):
    write_json(path / MESSAGE, {k: v for k, v in msg.items() if k != "archived"})


def resolve(ref):
    """A message's id from what was typed: the whole id, or a unique part of its start or end (a3f1)."""
    if ID.match(ref) and folder(ref):
        return ref
    ids = [p.name for p in every_folder()]
    hits = [i for i in ids if ref and (i.startswith(ref) or i.endswith(ref))]
    if len(hits) == 1:
        return hits[0]
    raise InboxError(f"no message {ref}" if not hits else f"{ref} matches {len(hits)} messages: give more of the id")


def every_folder():
    migrate()
    base = root()
    if not base.is_dir():
        return []
    return [p for p in base.iterdir() if ID.match(p.name) and (p / MESSAGE).is_file()]


def messages(archived=False):
    """The messages, the most recently changed first (an update brings one back to the top, as it is new again):
    the inbox's (archived=False), the archive's (True) or all (None)."""
    found = []
    for p in every_folder():
        try:
            msg = load(p)
        except InboxError:
            continue   # one broken file shouldn't hide the rest
        if archived is None or msg["archived"] == archived:
            found.append(msg)
    return sorted(found, key=lambda m: (m.get("updated") or m.get("at") or "", m["id"]), reverse=True)


def create(title, body, sender, task, actions, attach):
    """A new message; attach(dest_folder) copies its files in and returns their entries."""
    with locked() as base:
        mid = new_id(base)
        tmp = Path(tempfile.mkdtemp(dir=base, prefix=".new-"))
        try:
            stamp = now_iso()
            msg = {"v": VERSION, "id": mid, "title": title, "body": body, "at": stamp, "updated": stamp,
                   "read": None, "archived_at": None, "host": host(), "from": sender, "task": task, "attachments": attach(tmp, []), "actions": actions}
            save(tmp, msg)
            os.rename(tmp, base / mid)   # appears whole: a listing never sees one without its files
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return load(base / mid)


def update(mid, change):
    """change(msg, folder) edits the message in place; the version before is kept for revert. Returns (msg, rev)."""
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        msg = load(path)
        history = path / HISTORY
        history.mkdir(exist_ok=True)
        rev = 1 + max((int(p.stem) for p in history.glob("*.json") if p.stem.isdigit()), default=0)
        before = copy.deepcopy(msg)
        change(msg, path)
        write_json(history / f"{rev}.json", {k: v for k, v in before.items() if k != "archived"})
        msg["updated"], msg["read"] = now_iso(), None   # news again: unread, at the top
        save(path, msg)
    return msg, rev


def revert(mid, rev):
    """Back to the message as it was before update rev: that update's undo. Its new files go, later ones too. The user's
    marks (read, archived, the task made from it) stay as they are now: they aren't the sender's to undo (#4799)."""
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        old = path / HISTORY / f"{rev}.json"
        if not old.is_file():
            raise InboxError(f"message {mid} has no update {rev} to undo")
        msg, now = json.loads(old.read_text()), load(path)
        for k in MARKS:
            msg.pop(k, None)
            if k in now:
                msg[k] = now[k]
        keep = {a["name"] for a in msg.get("attachments", [])} | {MESSAGE, HISTORY}
        for p in path.iterdir():
            if p.name not in keep and not p.name.startswith("."):
                p.unlink()
        for p in (path / HISTORY).glob("*.json"):
            if p.stem.isdigit() and int(p.stem) >= rev:
                p.unlink()
        save(path, msg)
    return load(path)


def set_read(mid, read=True):
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        msg = load(path)
        msg["read"] = (msg.get("read") or now_iso()) if read else None
        save(path, msg)
    return load(path)


def set_made(mid, number):
    """The task made from it (Make a task, #3955): kept as its #N chip. Not news: neither unread again nor on top."""
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        msg = load(path)
        msg["made"] = number
        save(path, msg)
    return load(path)


def set_archived(mid, archived=True):
    """A field, not a move (#3513): the first time it was archived is kept, as read's is."""
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        msg = load(path)
        msg["archived_at"] = (msg.get("archived_at") or now_iso()) if archived else None
        save(path, msg)
    return load(path)


def delete(mid):
    """Gone for good: inbox_post's undo, a message just left. The user's way out is archive."""
    with locked():
        path = folder(mid)
        if path is None:
            raise InboxError(f"no message {mid}")
        msg = load(path)
        shutil.rmtree(path)
    return msg
