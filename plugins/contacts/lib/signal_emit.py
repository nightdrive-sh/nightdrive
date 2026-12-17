#!/usr/bin/env python3
"""Contacts on the signal bus (docs/signals.md, signals.json, Dashboard #3770): contact.added, contact.changed and
contact.removed, from the window's edits (edit.py) and from what a sync brought from the server.

    signal_emit.py before NAME…   the accounts' cards as they are, kept for after (bin/contacts' sync, before
                                  vdirsyncer)
    signal_emit.py after NAME…    what the sync changed in them since before, sent

A sync's changes are told apart by comparing each card file's size and time before and after vdirsyncer: the edits
made here were written before the snapshot, so only the server's come out. An account seen for the first time is
only the baseline (a new account would otherwise announce every card it has), and a sync sends at most MAX, the
bus's rate for a topic. Group cards (Apple's) are no one and send nothing.

Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails. Kept to
the standard library: Contacts works without the rest of Nightdrive.
"""

import contextlib
import fcntl
import json
import os
import socket
import sys
import time
import uuid
from pathlib import Path

import vcard

SRC = "contacts"
MAX = 20          # signals a sync sends at most (the bus passes 20 a second per topic)
FIELD_MAX = 200   # characters of a name in a signal
HEAD = 8192       # bytes of a card read for its name before a sync: FN comes early, an embedded photo after it
HOME = Path.home()
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share")) / "contacts"
STATE = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "contacts/before-sync.json"


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    path = socket_path()
    if path is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def person(text):
    """The card's shown name, or None for a group card (Apple keeps its groups as cards)"""
    name = ""
    for line in vcard.parse(text):
        key = line.name.upper()
        if key in ("X-ADDRESSBOOKSERVER-KIND", "KIND") and line.value.strip().lower() == "group":
            return None
        if key == "FN" and not name:
            name = vcard.unescape(line.value).strip()
    return name[:FIELD_MAX]


def card(topic, cid, text, by):
    """One card's signal: {id, name, account, by}; id is the card's path under the folder, the key"""
    if by == "user":
        written(cid)
    name = person(text) if text is not None else ""
    if name is None:
        return False
    return send(topic, {"id": cid, "name": name, "account": cid.split("/")[0], "by": by}, key=cid)


def snapshot(names, root=DATA_DIR):
    """{account: {card id: [size, mtime_ns]}} of the accounts that have a folder yet"""
    out = {}
    for name in names:
        folder = root / name
        if not folder.is_dir():
            continue
        out[name] = {str(p.relative_to(root)): [st.st_size, st.st_mtime_ns]
                     for p in folder.glob("*/*.vcf") for st in [p.stat()]}
    return out


def changes(before, after):
    """[(topic, card id)] from one snapshot to the next; an account missing from before is the baseline"""
    out = []
    for name, now in after.items():
        was = before.get(name)
        if was is None:
            continue
        out += [("contact.added", c) for c in now if c not in was]
        out += [("contact.changed", c) for c in now if c in was and now[c] != was[c]]
    for name, was in before.items():
        if name in after:
            out += [("contact.removed", c) for c in was if c not in after[name]]
    return out


def quick_name(path):
    """FN from the card's first HEAD bytes, unfolded, or "": a removed card's name, read before the sync took it"""
    try:
        with open(path, "rb") as f:
            head = f.read(HEAD).decode("utf-8", "replace")
    except OSError:
        return ""
    lines = head.replace("\r\n ", "").replace("\n ", "").splitlines()
    for line in lines:
        key, sep, value = line.partition(":")
        if sep and key.split(";")[0].split(".")[-1].upper() == "FN":
            return vcard.unescape(value).strip()[:FIELD_MAX]
    return ""


def before(names, root=DATA_DIR):
    cards = snapshot(names, root)
    known = {cid: quick_name(root / cid) for book in cards.values() for cid in book}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"cards": cards, "names": known}))


@contextlib.contextmanager
def locked():
    """STATE kept to one at a time: an edit's written() between after()'s read and its unlink would write the snapshot
    back after it, and two edits at once share its temporary file"""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE.with_suffix(".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def written(cid, root=DATA_DIR):
    """A card the window saved or removed during a sync (before() has kept its snapshot): its state now goes into the
    snapshot, so after() doesn't send it once more, by sync, after edit.py's by user. Changed again by the server
    meanwhile, its size or time differs from this and it is sent as the sync's"""
    if not STATE.exists():
        return                  # no sync running: no lock file made for nothing
    with locked():
        note_written(cid, root)


def note_written(cid, root):
    try:
        was = json.loads(STATE.read_text())
    except (OSError, ValueError):
        return                  # no sync running
    book = was.get("cards", {}).get(cid.split("/")[0])
    if book is None:
        return                  # an account seen for the first time: after() sends nothing of it anyway
    try:
        st = (root / cid).stat()
        book[cid] = [st.st_size, st.st_mtime_ns]
    except OSError:
        book.pop(cid, None)     # removed
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(was))
    tmp.replace(STATE)


def after(names, root=DATA_DIR):
    """Sends what the sync changed: a removed card by the name before() read, as its file is gone"""
    with locked():
        return send_changes(names, root)


def send_changes(names, root):
    try:
        was = json.loads(STATE.read_text())
    except (OSError, ValueError):
        return 0
    sent = 0
    for topic, cid in changes(was.get("cards", {}), snapshot(names, root)):
        if sent >= MAX:
            break
        if topic == "contact.removed":
            # Its name as read before; a group card's was read too, but a removed group is rare enough to tell
            sent += send(topic, {"id": cid, "name": was.get("names", {}).get(cid, ""), "account": cid.split("/")[0],
                                 "by": "sync"}, key=cid)
            continue
        try:
            text = (root / cid).read_text(errors="replace")
        except OSError:
            continue
        sent += card(topic, cid, text, "sync")
    STATE.unlink(missing_ok=True)
    return sent


if __name__ == "__main__":
    command, names = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    try:
        if command == "before":
            before(names)
        elif command == "after":
            after(names)
        else:
            sys.exit(__doc__)
    except Exception as e:   # noqa: BLE001 - a signal that can't go never fails the sync
        print(f"Contacts' signals: {e}", file=sys.stderr)
