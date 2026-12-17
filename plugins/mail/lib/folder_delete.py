#!/usr/bin/env python3
"""Deleting one of your own folders (folders.py delete) without losing a message (#4713).

The folder used to go as soon as the mail notmuch knew of was back in the inbox: what a phone or the server's filter
had put there since the last sync (other folders than INBOX sync every 5 minutes), or a file fetched but not yet
indexed, went with it, here and on the server, and so did a folder inside it (Offers/2025). Now, under the sync's
lock so no fetch comes in between:

1. A folder with folders inside it, here or on the server, isn't deleted. The server is asked before anything moves,
   so one out of reach (or a name it can't take) changes nothing.
2. The folder is synced (mbsync, its channel alone) and indexed (notmuch new), so all it holds is known.
3. Its mail moves to the inbox (move.py), announced as old; what was never seen (in new/) stays unread (--unread).
4. Only if nothing is left in it here, and the server's copy holds no message but those moved, is it deleted: on the
   server, then its rules, its folder here and its channel. Otherwise an error says why, and nothing is deleted (what
   had moved stays in the inbox).
"""

import email.parser
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys

import folders
import ids
import isync
import rules
import sorting

HERE = os.path.dirname(os.path.abspath(__file__))
MAILDIR = {"cur", "new", "tmp"}
LIST_LINE = re.compile(rb'\(([^)]*)\) (NIL|"((?:[^"\\]|\\.)*)")')


def inner(path):
    """The folders inside a maildir: anything but its cur, new and tmp (mbsync's state files are files)."""
    try:
        return sorted(n for n in os.listdir(path) if n not in MAILDIR and os.path.isdir(os.path.join(path, n)))
    except OSError:
        return []


def left(path):
    """The messages still in a maildir's cur and new."""
    n = 0
    for sub in ("cur", "new"):
        try:
            n += sum(1 for f in os.listdir(os.path.join(path, sub)) if not f.startswith("."))
        except FileNotFoundError:
            pass
    return n


def message_id(header):
    value = email.parser.HeaderParser().parsestr(header.decode("utf-8", "replace")).get("Message-ID") or ""
    m = re.search(r"<([^<>]+)>", value)
    return (m.group(1) if m else value).strip() or None


def server_look(imap, box):
    """What the server's folder holds: None if there is none, else (the folders inside it, [the Message-ID of each
    message not marked deleted, None for one without])."""
    typ, found = imap.list('""', folders.quoted(box))
    found = [f for f in found or [] if isinstance(f, bytes)]
    if typ != "OK" or not found:
        return None
    m = LIST_LINE.match(found[0])
    flags, delim = (m.group(1).lower(), (m.group(3) or b"").decode()) if m else (b"", "")
    children = []
    if delim:
        typ, sub = imap.list('""', folders.quoted(box + delim + "*"))
        children = [s for s in sub or [] if isinstance(s, bytes)] if typ == "OK" else []
    elif b"\\haschildren" in flags:
        children = [b"?"]
    typ, said = imap.select(folders.quoted(box), readonly=True)
    if typ != "OK":
        raise RuntimeError(f"The server didn't open {box}: {said[0].decode(errors='replace') if said else typ}")
    mids = []
    if int(said[0] or 0):
        typ, data = imap.fetch("1:*", "(FLAGS BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
        if typ != "OK":
            raise RuntimeError(f"The server didn't list {box}'s messages")
        for item in data:
            if isinstance(item, tuple) and b"\\deleted" not in item[0].lower():
                mids.append(message_id(item[1]))
    return children, mids


def looked(box, account):
    imap = folders.connect(account)
    try:
        return server_look(imap, box)
    finally:
        folders.logout(imap)


def sync(m, name, root):
    """The folder's channel synced alone, then the mail indexed: what came into it since the last sync is known."""
    channel = isync.channel_for(m, name, root=root)
    if channel:
        p = subprocess.run(["mbsync", "-c", isync.config(), "-q", channel], capture_output=True, text=True)
        if p.returncode:
            last = (p.stderr.strip().splitlines() or [f"exit status {p.returncode}"])[-1]
            raise RuntimeError(f"{name} couldn't be synced first ({last}). Nothing was deleted.")
    folders.notmuch("new", "--quiet", "--no-hooks")


def move_back(m, name):
    """Every message in the folder to the inbox, announced as old: the ids of those that moved."""
    where = f"{m}/{name}"
    query = f'(path "{where}/**")'
    if not folders.notmuch("search", "--output=messages", "--exclude=false", "--query=sexp", query).split():
        return []
    out = subprocess.run([sys.executable, os.path.join(HERE, "move.py"), "--sexp", "--unread", "INBOX", query, where],
                         capture_output=True, text=True, check=True).stdout
    result = json.loads(out)
    if result.get("error"):
        raise RuntimeError(result["error"])
    moved = result.get("ids", [])
    if moved:
        sorting.tag(["+inbox", "+notified"], ids.messages(moved))
    return moved


def refuse_inner(name, here, there):
    if here or there:
        shown = ", ".join(here) if here else "on the server"
        raise RuntimeError(f"{name} has folders inside it ({shown}): move their mail out and delete them first."
                           " Nothing was deleted.")


def delete(account, name, root):
    m = folders.maildirs().get(account)
    if not m or name not in folders.own(os.path.join(root, m)):
        raise ValueError(f"No folder {name} in {account}")
    path = os.path.join(root, m, name)
    refuse_inner(name, inner(path), [])
    box, server = isync.far_box(m, name, root=root)
    if not (box and server):
        box = None
    os.makedirs(os.path.dirname(folders.FETCH_LOCK), exist_ok=True)
    with open(folders.FETCH_LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # 1. The server first: out of reach, or the folder there with folders inside it, and nothing has changed
        if box:
            try:
                before = looked(box, server)
            except (OSError, folders.imaplib.IMAP4.error, RuntimeError) as e:
                raise RuntimeError(f"The server couldn't be reached: {e or type(e).__name__}. Nothing was deleted.")
            refuse_inner(name, [], before[0] if before else [])
        # 2.–3. All it holds known, then back to the inbox
        sync(m, name, root)
        refuse_inner(name, inner(path), [])
        moved = move_back(m, name)
        # 4. Nothing left here, nothing on the server but what moved
        n = left(path)
        if n:
            raise RuntimeError(f"{n} message{'s' if n != 1 else ''} in {name} couldn't be moved to the inbox."
                               " Nothing was deleted; what moved is in the inbox.")
        on_server = False
        if box:
            try:
                now = looked(box, server)
                if now:
                    refuse_inner(name, [], now[0])
                    strangers = [i for i in now[1] if i not in set(moved)]
                    if strangers:
                        raise RuntimeError(
                            f"The server's {name} holds {len(strangers)} message{'s' if len(strangers) != 1 else ''}"
                            " Mail hasn't fetched yet. Nothing was deleted; what moved is in the inbox."
                            " Delete it again after the next sync.")
                    on_server = folders.server_delete_box(box, server)
            except (OSError, folders.imaplib.IMAP4.error) as e:
                raise RuntimeError(f"Its mail is back in the inbox, but the server couldn't be reached:"
                                   f" {e or type(e).__name__}. Nothing was deleted; delete it again later.")
        gone = rules.remove_where(lambda r: r["account"] == account and r["folder"] == name)
        # Only cur, new, tmp (all empty but tmp's leftovers) and mbsync's state files are in it now
        refuse_inner(name, inner(path), [])
        shutil.rmtree(path)
        isync.remove(m, name)
        folders.notmuch("new", "--quiet", "--no-hooks")
    # The inbox's new files go up now, not at the timer's round (not from the tests' throwaway mail)
    if not os.environ.get("NIGHTMAIL_NO_SYNC"):
        subprocess.Popen([folders.NIGHTMAIL, "sync"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    return {"moved": len(moved), "rules": gone, "server": on_server}
