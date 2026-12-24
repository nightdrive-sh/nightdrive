"""The log of Claude's changes for undo.py: ~/.local/state/nightdrive/claude-changes.jsonl, a JSON object a line,
oldest first. Each change tool's call is an entry with what undoes it (and what does it again), so the notification's
Undo and Claude's undo_change both work from here, also after the server that made the change has gone.

An entry: {id, time, tool, notice, arguments, before, do, stdin, undo, undo_stdin, dir, timeout, state, at}
    id         1, 2, 3…: what Claude names in undo_change
    before     the state the tool's `before` command reported (what undo puts back), {} without one
    do, stdin  the command as it ran, for redo; undo the argv that undoes it; both run in dir
    undo_stdin the undo's stdin text, for a tool with an `undo_stdin` template; none elsewhere
    remake     the tool's `undo` template as it was (undo.py now rebuilds a redo's undo by the tool's own)
    state      "done" or "undone", since `at`
    deletes    the tool removes something (files_trash): kept while its Undo is on screen (kept)
    server     the MCP server that made it (undo.server_id): undo_change without an id undoes only its own
    batch      the id of the first change of its batch, whose notification it shares (batch.py); none without one
    many       the tool's notice_many, the batch's line when all of it is that tool's
    ask        the Ask Claude conversation that made it (undo_turn.py: the small card's Undo); none elsewhere
"""

import fcntl
import json
import os
import time
from datetime import datetime
from contextlib import contextmanager
from pathlib import Path

FILE = Path.home() / ".local/state/nightdrive/claude-changes.jsonl"
# Older entries leave the log: by then what they changed has likely been changed again, and undoing it would surprise
KEEP = 100
HOLD = 3600       # seconds a change's notification offers Undo (undo.NOTICE_FOR)
HOLD_MAX = 400    # older deletions kept for it at most: a flood of them can't grow the log without end
# A change joins the batch before it (one notification, one Undo: batch.py) when the same server, so the same
# conversation, made it in the same area at most BATCH_GAP seconds after the batch's last one. Claude's calls for one
# request come seconds apart, a card or a long thought between them stretches that to a minute at most; after a
# longer pause it is more likely a new request, whose change the earlier ones' Undo shouldn't take along. BATCH_SPAN
# ends a batch that keeps going (a long session, a change a minute), so one Undo never reaches back further than that.
BATCH_GAP = 90
BATCH_SPAN = 600


def now():
    # time.time() given: strftime's own clock lags it by some ms, so a change made as a second turned was logged in the
    # one before, and a turn's Undo (undo_turn.made) took it for an earlier turn's (#5053)
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time()))


def age(entry):
    """Seconds since the entry was made; None when its time can't be read."""
    try:
        return time.time() - datetime.strptime(entry["time"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def kept(entries):
    """What the log keeps: the last KEEP entries, and before them a deletion still in place whose notification still
    offers Undo (#1881). Else a run of cheap changes (a hundred notes) pushes a trashed file's way back out of the log
    while its button is on screen, and pressing it finds nothing."""
    older, recent = entries[:-KEEP], entries[-KEEP:]
    # A batch's row is shown again with each change in it, so its first change's Undo lasts up to BATCH_SPAN longer
    held = [e for e in older if e.get("deletes") is True and e.get("state") == "done"
            and (a := age(e)) is not None and a < HOLD + BATCH_SPAN]
    return held[-HOLD_MAX:] + recent


@contextmanager
def flock(name):
    """An exclusive lock beside the log, held for the with block."""
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(FILE.parent / f".{name}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def read():
    """The entries, oldest first; a line that isn't an entry (a write cut short) is skipped."""
    try:
        lines = FILE.read_text().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("id"), int):
            out.append(entry)
    return out


def write(entries):
    """The whole log at once (a file beside it, renamed over it), so a reader never sees half of it. Readable by the
    user alone (600): it holds the tools' arguments, a draft's text say (#1837); a log from before gets it here too."""
    tmp = FILE.with_name(FILE.name + ".tmp")
    # ASCII: an argument's lone surrogate (a file name's undecodable byte, "\udc80") can't be written as UTF-8, and
    # the change it belongs to has already been made (#4733)
    text = "".join(json.dumps(e, ensure_ascii=True) + "\n" for e in kept(entries))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)   # a .tmp left behind by a crash keeps its old mode through O_CREAT
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, FILE)
    except BaseException:
        tmp.unlink(missing_ok=True)   # a full disk: the log stays as it was, without a half-written copy beside it
        raise


def private():
    """The log readable by the user alone, also one from before write() made it so: it stayed 644 until the next change
    (#1865). `nightdrive mcp install` and `status` (Settings' Access page reads it) call it."""
    try:
        if FILE.stat().st_mode & 0o077:
            FILE.chmod(0o600)
    except OSError:
        pass


@contextmanager
def editing():
    """The entries under the log's lock, written back when the block ends: a short lock, never held while a command
    runs (an undo can take minutes, and the server's next change mustn't wait for it)."""
    with flock("claude-changes"):
        entries = read()
        yield entries
        write(entries)


def add(entry, batch=False):
    """Appends an entry with the next id and the time; returns it. batch: it has a notification, which it shares with
    the batch it joins (batch_for), chosen under the lock so two changes at once can't both start one."""
    with editing() as entries:
        entry = {"id": max((e["id"] for e in entries), default=0) + 1, "time": now(), **entry, "state": "done"}
        entry["at"] = entry["time"]
        if batch:
            entry["batch"] = batch_for(entries, entry)
        entries.append(entry)
    return entry


def batch_for(entries, entry):
    """The batch a new entry joins: that of the newest batched entry of its server and area, when that one is at most
    BATCH_GAP old, the batch's first at most BATCH_SPAN, and all of it still in place (after an Undo its row offers
    Redo, which a new change mustn't join); else a batch of its own, its own id."""
    server, area = entry.get("server"), entry.get("area")
    if not server:   # no conversation to tell apart: each its own row, as before
        return entry["id"]
    last = next((e for e in reversed(entries) if "batch" in e and e.get("server") == server
                 and e.get("area") == area), None)
    gap = age(last) if last is not None else None
    if gap is None or gap > BATCH_GAP:
        return entry["id"]
    members = [e for e in entries if e.get("batch") == last["batch"]]
    first = age(members[0]) if members else None
    if first is None or first > BATCH_SPAN or any(e.get("state") != "done" for e in members):
        return entry["id"]
    return last["batch"]


def batch(lead):
    """The entries of a batch, oldest first, by its first one's id; an entry from before batches is one of its own."""
    return [e for e in read() if e.get("batch", e["id"]) == lead]


def get(entry_id):
    return next((e for e in read() if e["id"] == entry_id), None)


def mark(entry_id, state, **fields):
    """Sets an entry's state (done or undone) and when it got it, and any other fields given (a redo's new undo)."""
    with editing() as entries:
        for e in entries:
            if e["id"] == entry_id:
                e.update(fields)
                e["state"], e["at"] = state, now()


def serial():
    """Held while an undo or redo runs, so the notification's button and Claude can't run the same one twice."""
    return flock("claude-undo")
