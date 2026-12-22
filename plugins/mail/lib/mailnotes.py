#!/usr/bin/env python3
"""Your own notes on messages (#5670): written under a message in Mail, never sent and never on the mail server.

    mailnotes.py list [ID] [--json]         every note, oldest first, or a message's or a thread's
    mailnotes.py add [--json] ID TEXT       a new note on a message (a thread: on its newest message)
    mailnotes.py edit [--json] NOTE TEXT    another text for a note
    mailnotes.py delete [--json] NOTE       a note away; prints it, for restore
    mailnotes.py change [--json]            the window's edit and delete, from JSON on stdin: {note, was, text}, text null
                                            to delete. Only while the note's text is still was, what the user saw:
                                            else it fails, or with message in it text becomes a new note there, so an
                                            edit made elsewhere meanwhile is never written over
    mailnotes.py restore [--json]           a deleted note back, from the JSON delete printed, on stdin

TEXT "-" is read from stdin; ID is a message's id or thread:…, exactly (ids.py), NOTE a note's id as list gives it.
With --json the answer is one JSON object, {"error": …} with exit 1 when it fails.

A note is kept by its message's Message-ID, not by a file or a folder, so it stays with the message wherever that is
moved. Each is a file of its own, ~/.local/share/nightdrive/mail-notes/<note>.json: {id, message, text, created,
updated}. One file a note, so the Hub can carry them as they are (#5672): notes written on two computers, on the same
message too, are two files and never a conflict, a deletion is a file gone, and only the same note edited on both has
to be settled (updated says which is newer). A field this version doesn't know is kept when a note is edited. They
are private: mode 600 in a folder of mode 700.
"""

import argparse
import contextlib
import fcntl
import json
import os
import re
import secrets
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import browse
import ids

NOTE_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}")     # a file's name too, so nothing else reaches the disk
TEXT_MAX = 10_000       # characters: a note, not a document
LOCK = ".lock"          # hidden, which the Hub's scan leaves alone


class Changed(ValueError):
    """The note isn't as the user saw it when they began to change it"""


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


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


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
        return bool(NOTE_ID.fullmatch(d["id"])) and all(datetime.fromisoformat(d[k]).tzinfo for k in ("created", "updated"))
    except ValueError:
        return False


def read(path):
    """The note in a file, or None where it isn't one (cut off, edited by hand, another file's name in it)."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if valid(d) and d["id"] == path.stem else None


def write(note):
    """The whole file or none of it: written beside and moved in place. mkstemp makes it mode 600."""
    fd, tmp = tempfile.mkstemp(dir=root(), prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(note, f, ensure_ascii=False, indent=2)
            f.write("\n")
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


def by_message():
    """{message's id: its notes, oldest first}"""
    out = {}
    for n in every():
        out.setdefault(n["message"], []).append(n)
    return out


def existing(note):
    path = place(note)
    d = read(path)
    if not d:
        raise LookupError(f"The note {note} " + ("can't be read" if path.exists() else "isn't there any more"))
    return d


def clean(text):
    """The text to keep: no blank lines around it, no control characters but tabs and line breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(c for c in text if c in "\n\t" or (ord(c) >= 32 and ord(c) != 127)).strip()
    if not text:
        raise ValueError("A note needs a text")
    if len(text) > TEXT_MAX:
        raise ValueError(f"A note holds at most {TEXT_MAX} characters, this has {len(text)}")
    return text


def messages_of(ident):
    """A thread's messages by date, or the one message ident names, as notmuch show has them, without deleted drafts.
    exact: a stranger's Message-ID may hold what a typed id can't."""
    query = ids.exact(ident)
    whole = "true" if ident.startswith("thread:") else "false"
    out = ids.notmuch("show", "--format=json", "--body=false", f"--entire-thread={whole}", "--exclude=false",
                      "--query=sexp", query)
    return browse.by_date([m for m in browse.walk(json.loads(out or "[]"), []) if m])


def message_for(ident):
    """The message a new note goes under. Not a draft: its Message-ID changes each time it is saved, and the note
    would be left on none."""
    msgs = [m for m in messages_of(ident) if "draft" not in m.get("tags", [])]
    if not msgs:
        raise ValueError("A draft can't have a note: it becomes another message each time it is saved")
    return msgs[-1]["id"]


def listed(ident=None):
    if ident is None:
        return every()
    of = {m["id"] for m in messages_of(ident)}
    return [n for n in every() if n["message"] in of]


def add(ident, text):
    text, message, t = clean(text), message_for(ident), datetime.now().astimezone()
    note = {"id": t.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4), "message": message, "text": text,
            "created": t.isoformat(timespec="seconds"), "updated": t.isoformat(timespec="seconds")}
    with locked():
        write(note)
    return note


def unchanged(d, was):
    if was is not None and d["text"] != was:
        raise Changed("The note was changed elsewhere meanwhile")


def edit(note, text, was=None):
    text = clean(text)
    with locked():
        d = existing(note)
        unchanged(d, was)
        if d["text"] == text:
            return d
        d = {**d, "text": text, "updated": now()}
        write(d)
    return d


def delete(note, was=None):
    with locked():
        d = existing(note)
        unchanged(d, was)
        place(note).unlink()
    return d


def change(what):
    if not isinstance(what, dict) or not isinstance(what.get("was"), str):
        raise ValueError("change takes {note, was, text} as JSON")
    if what.get("text") is None:
        return delete(what.get("note"), what["was"])
    try:
        return edit(what.get("note"), what["text"], what["was"])
    except (Changed, LookupError):
        if not what.get("message"):
            raise
        return add(what["message"], what["text"])


def restore(note):
    if not valid(note):
        raise ValueError("That isn't a note as delete printed it")
    with locked():
        if place(note["id"]).exists():
            raise ValueError("The note is there already")
        write(note)
    return note


def shown(note):
    when = datetime.fromisoformat(note["created"]).astimezone().strftime("%Y-%m-%d %H:%M")
    return f"{note['id']}  {when}  {note['message']}\n" + "\n".join("  " + line for line in note["text"].split("\n"))


def arguments(argv):
    p = argparse.ArgumentParser(prog="nightmail note", description="Your own notes on messages, kept on your computers only.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name, *names, **kw):
        s = sub.add_parser(name, **kw)
        s.add_argument("--json", action="store_true")
        for n in names:
            s.add_argument(n)
        return s
    command("list", help="every note, or a message's or thread's").add_argument("id", nargs="?")
    command("add", "id", "text", help="a new note on a message, or a thread's newest (TEXT -: from stdin)")
    command("edit", "note", "text", help="another text for a note")
    command("delete", "note", help="a note away")
    command("change", help="the window's edit or delete, from JSON on stdin")
    command("restore", help="a deleted note back, from delete --json on stdin")
    return p.parse_args(argv)


def run(a):
    if a.cmd == "list":
        found = listed(a.id)
        return {"notes": found}, "\n\n".join(map(shown, found)) or "No notes"
    if a.cmd == "change":
        note = change(json.load(sys.stdin))
    elif a.cmd == "restore":
        note = restore(json.load(sys.stdin))
    elif a.cmd == "delete":
        note = delete(a.note)
    else:
        text = sys.stdin.read() if a.text == "-" else a.text
        note = add(a.id, text) if a.cmd == "add" else edit(a.note, text)
    return note, {"delete": "Deleted ", "restore": "Restored "}.get(a.cmd, "") + shown(note)


def main(argv):
    a = arguments(argv)
    try:
        data, text = run(a)
    except (LookupError, ValueError, OSError, ids.subprocess.CalledProcessError) as e:
        why = (getattr(e, "stderr", "") or "").strip() or str(e)
        if a.json:
            print(json.dumps({"error": why}, ensure_ascii=False))
            return 1
        sys.exit(why)
    print(json.dumps(data, ensure_ascii=False) if a.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
