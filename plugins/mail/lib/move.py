#!/usr/bin/env python3
"""Moves the messages of a notmuch query to a sibling folder of the one they are in (the account's Trash, Archive …).

    move.py [--sexp] [--unread] FOLDER QUERY [FROM …]     e.g. move.py Trash thread:0000000000000005 example/INBOX
    move.py --ids [--unread] FOLDER [FROM …]              the messages' ids on stdin, a JSON list

QUERY is notmuch's infix syntax (Mail's window), or with --sexp its s-expression syntax (inbox.py, whose ids are
quoted strings there: ids.py). --ids is for any number of messages (the window's ⌘Z after thousands moved), which one
argument doesn't hold (#5834).

FROM are the folders files may move from: "account/INBOX" (under ~/Mail), or "INBOX" for that folder in any account.
A message's files elsewhere stay: one mailed between two of your accounts is in both, and only the account being
looked at moves its copy. Without FROM, every file of the message moves.

Each file moves from <account>/<folder>/{cur,new}/ to <account>/FOLDER/cur/, without the ,U= (UID) part of its name
so the sync tool uploads it as a new message there and removes it from where it was. A file from new/ (no client has
seen it) is marked read on the way, unless --unread (sorting.py, classify.py: mail sorted into your own folder is
still to be read). Files already in FOLDER stay, and
a message that has a file in FOLDER already only leaves the other folders (no second copy).

An account with `all-mail = yes` in account.conf (Gmail, whose Archive is All Mail) holds every message in Archive,
and a message deleted there is deleted for good. Its Archive files are never moved or removed: a message found only
there is copied to FOLDER instead, and archiving is leaving the inbox (Gmail keeps the message in All Mail).
Prints {"moved": N files, "ids": [the messages that moved]} (for their tags and undo) or {"error": "..."}: both when
only some moved, as one that can't be moved doesn't stop the rest (#5840). A file notmuch knows by a name mbsync has
since changed is found again (notmuch new) rather than passed by.
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys

import compose
import ids
from ids import notmuch

ARCHIVE = "Archive"
INBOX = "INBOX"
EX_TEMPFAIL = 75


def index():
    """notmuch new, whose 75 (a sync renamed a file while it scanned, compose.notmuch_new) is no failure: the rest is
    indexed, and a move happens just while mbsync syncs."""
    done = subprocess.run(["notmuch", "new", "--quiet", "--no-hooks"], capture_output=True, text=True)
    if done.returncode not in (0, EX_TEMPFAIL):
        raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout, done.stderr)


def all_mail_dirs():
    """The account folders whose Archive is All Mail."""
    try:
        return {a["maildir"] for a in compose.accounts().values() if a.get("all-mail", "no").lower() in ("yes", "true")}
    except SystemExit:
        return set()


def folder(path):
    return os.path.basename(os.path.dirname(os.path.dirname(path)))       # …/<account>/<folder>/cur/<file>


def account_dir(path):
    return os.path.dirname(os.path.dirname(os.path.dirname(path)))


def target(path, dest, unread=False):
    """Where a file goes in the folder dest: cur/, with no UID, and flags if it came from new/."""
    d = os.path.join(account_dir(path), dest, "cur")
    os.makedirs(d, exist_ok=True)
    name = re.sub(r",U=\d+", "", os.path.basename(path))
    if ":2," not in name:
        name += ":2," if unread else ":2,S"
    return os.path.join(d, name)


def all_files(mids):
    """{message id: its files}, a notmuch run for every batch of them. One whose file mbsync renamed
    meanwhile isn't in it (notmuch show opens each, and ends with 1): files_of asks for that by itself."""
    import browse       # only here: the window's own move is mostly of one message
    found = {}
    for query in ids.batches(mids):
        try:
            out = subprocess.run(["notmuch", "show", "--format=json", "--body=false", "--entire-thread=false",
                                  "--exclude=false", "--query=sexp", query],
                                 capture_output=True, text=True).stdout
            found.update((m["id"], m["filename"]) for m in browse.walk(json.loads(out or "[]"), []))
        except (ValueError, OSError):
            pass
    return found


def files_of(mid):
    """A message's files, as notmuch has them (some may be gone from the disk)."""
    # Its own id, quoted: a Message-ID with a quote in it can't widen the search to other mail
    found = notmuch("search", "--output=files", "--exclude=false", "--query=sexp", ids.message(mid)).split("\n")
    return [f for f in found if f]


def copy(path, to):
    """A copy whole or not at all: half a message (a full disk) would be indexed, and go to the server."""
    try:
        shutil.copy2(path, to)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(to)
        raise


def move_one(files, dest, unread, source, kept):
    """One message's files out of the source folders into dest: ([the files that moved], [why each of the others
    didn't]). ([], []): none was there to move."""
    moved, failed = [], []

    def each(paths, act):
        for f in paths:
            try:
                act(f)
                moved.append(f)
            except OSError as e:
                failed.append(str(e))

    for acc in {account_dir(f) for f in files}:
        mine = [f for f in files if account_dir(f) == acc]
        src = [f for f in mine if source(f)]
        if not src:
            continue
        protected = [f for f in src if folder(f) == ARCHIVE and os.path.basename(acc) in kept]
        movable = [f for f in src if folder(f) != dest and f not in protected]
        if any(folder(f) == dest for f in mine):
            each(movable, os.remove)
        elif movable:
            each(movable, lambda f: os.rename(f, target(f, dest, unread)))
        elif protected:
            each(protected[:1], lambda f: copy(f, target(f, dest, unread)))
    return moved, failed


def move_files(dest, query, sources=(), unread=False, syntax=("--query=sexp",)):
    """Moves the query's messages (or those of a list of queries: ids.batches) to dest: (how many files, [the ids of
    the messages that moved], why the rest didn't or ""). The caller tags those that moved also when there is a why.
    RuntimeError when it couldn't, and nothing moved."""
    try:
        return moved_files(dest, query, sources, unread, syntax)
    except (subprocess.CalledProcessError, OSError) as e:
        raise RuntimeError(str(e)) from e


def moved_files(dest, query, sources, unread, syntax):
    root = notmuch("config", "get", "database.path").strip()

    def source(f):
        where = os.path.relpath(os.path.dirname(os.path.dirname(f)), root)      # account/folder
        return not sources or any(s == where or "/" not in s and s == folder(f) for s in sources)

    def lost(files):
        return any(not os.path.exists(f) for f in files)

    queries = [query] if isinstance(query, str) else query
    found = list(dict.fromkeys(mid for q in queries for mid in ids.printed(
        notmuch("search", "--output=messages", "--exclude=false", *syntax, "--", q))))
    if not found:
        return 0, [], ""
    known = all_files(found) if len(found) > 1 else {}
    kept = all_mail_dirs()
    moved, done, failed, rescanned = 0, [], [], False
    out = []            # the messages that moved with no file left in an inbox
    for mid in found:
        # What fails with one message (mbsync renames its file just now, a full disk) is its own: the rest still move,
        # and those moved already are told, or they would keep their inbox tag and have no undo (#5840)
        try:
            files = known.get(mid)
            if files is None or lost(files):
                files = files_of(mid)
            if not rescanned and lost(files):
                # A file mbsync renamed (a flag changed by a sync, or on a phone) and notmuch hasn't seen yet: read the
                # folders again once, so the message moves by its new name instead of being passed by (#4713)
                rescanned = True
                index()
                files = files_of(mid)
        except (subprocess.CalledProcessError, OSError) as e:
            failed.append(str(e))
            continue
        there = [f for f in files if os.path.exists(f)]
        # Renamed again since that one reading: said, not passed by as if it had moved
        failed += [f"{os.path.basename(f)} was renamed by a sync just now" for f in files
                   if source(f) and f not in there][:1]
        gone, why = move_one(there, dest, unread, source, kept)
        failed += why
        if gone:
            moved += len(gone)
            done.append(mid)
            if not any(folder(f) == INBOX and f not in gone for f in files):
                out.append(mid)
    if moved:
        try:
            index()
        except (subprocess.CalledProcessError, OSError) as e:
            failed.append(str(e))
            # The callers take the inbox tag from what has no file in an inbox, as the index has it, and it still has
            # these there: they would stay tagged once it is read again. Here it is known what has left
            if dest != INBOX:
                for query in ids.batches(out):
                    notmuch("tag", "--query=sexp", "-inbox", "--", query)
    elif failed:
        raise RuntimeError(failed[0])
    return moved, done, failed[0] if failed else ""


def main():
    args = sys.argv[1:]
    unread = "--unread" in args
    args = [a for a in args if a != "--unread"]
    syntax = ["--query=sexp"] if args[:1] in (["--sexp"], ["--ids"]) else []
    if args[:1] == ["--ids"]:
        dest, *sources = args[1:]
        query = ids.batches(json.load(sys.stdin))
    else:
        dest, query, *sources = args[len(syntax):]
    # Only the messages that did move: a caller tags (and undoes) those, not what the query asked for
    moved, done, why = move_files(dest, query, sources, unread, syntax)
    print(json.dumps({"moved": moved, "ids": done, **({"error": why} if why else {})}))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print(json.dumps({"error": str(e)}))
