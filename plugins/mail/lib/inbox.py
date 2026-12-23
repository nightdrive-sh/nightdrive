#!/usr/bin/env python3
"""Archiving and deleting from the inbox without Mail's window: for the notifications' buttons, scripts and Claude's
tools (mcp.json).

    inbox.py archive ID…             the inbox's copies to Archive, as Mail's a does
    inbox.py unarchive ID…           back to the inbox (archive's undo: the ids it printed, whatever they hold)
    inbox.py delete [--check] ID…    the inbox's copies to Trash, as Mail's d does

An ID is a message's id as the database has it (a stranger's may lack an @ or hold a quote), or a thread
("thread:0000000000000005"): then its messages in the inbox. Each must find exactly one message or thread (ids.exact),
or nothing moves: an id is never a query. Only what is in the inbox moves, so your own replies stay in Sent, and the moves are move.py's (Gmail's All Mail is kept). Prints
{"moved": N, "ids": [the messages moved], "subjects": "…"}, with "failed": why when some couldn't be moved (on stderr
too); nothing moved is an error, and so is an unarchive of only some, as an undo that isn't whole. An unarchive
tried again after one that was ended midway moves the rest; with all in the inbox already it moves 0, no error (#5847).

delete --check reads {"subjects": […]} on stdin, one for each ID in order, as `nightmail search` or `thread` gave them
(Claude's confirmation card shows them, since an id says nothing to the user), and deletes nothing if one isn't the
subject of its ID. Failures go to stderr with exit status 1. For Claude (NIGHTDRIVE_MCP=1), the mail Access › Mail
keeps from it (blocked.py) is as if it weren't there: not moved, not named.
"""

import json
import os
import subprocess
import sys

import blocked
import browse
import ids
import sorting
from ids import notmuch
from move import account_dir, files_of, folder, move_files

INBOX = "(tag inbox)"
IN_INBOX = '(folder (rx "INBOX$"))'
ARCHIVED = '(folder (rx "Archive$"))'
SHOWN = f"(and {INBOX} {IN_INBOX})"     # in the inbox: the tag alone may be from an unarchive ended before it moved
SUBJECTS_MAX = 100   # characters of "subjects", the line of a notification
BLOCK = None         # for Claude, the mail Access › Mail keeps from it (blocked.query), set by main


def subject(query):
    """The subject of what an s-expression (ids.py) finds: a thread's, or a message's."""
    if BLOCK:
        # notmuch gives a thread (and so a message searched for) its first message's subject, matched or not: for
        # Claude, that of the oldest message it may see (browse.visible_only)
        shown = json.loads(notmuch("show", "--format=json", "--body=false", "--entire-thread=false", "--exclude=false",
                                   "--query=sexp", query) or "[]")
        msgs = sorted(browse.walk(shown, []), key=lambda m: m["timestamp"])
        if not msgs:
            raise LookupError("No such message or thread")
        return msgs[0]["headers"].get("Subject", "")
    found = json.loads(notmuch("search", "--format=json", "--exclude=false", "--limit=1", "--query=sexp", query) or "[]")
    if not found:
        raise LookupError("No such message or thread")
    return found[0].get("subject", "")


def subjects_of(query):
    """The subjects a thread (or a message) goes by: the thread's, and each of its messages' ("Re: …")."""
    whole = "--entire-thread=false" if BLOCK else "--entire-thread=true"   # Claude's: not the blocked ones' subjects
    shown = json.loads(notmuch("show", "--format=json", "--body=false", whole, "--exclude=false", "--query=sexp",
                               query) or "[]")
    return {subject(query).strip()} | {m["headers"].get("Subject", "").strip() for m in browse.walk(shown, [])}


def check(idents, terms, shown):
    """Each ID's subject is one the user was shown for it."""
    if len(shown) != len(idents):
        raise LookupError(f"Nothing deleted: {len(idents)} ids but {len(shown)} subjects; give one subject for each.")
    for ident, query, said in zip(idents, terms, shown):
        if str(said).strip() not in subjects_of(query):
            raise LookupError(f"Nothing deleted: {ident}'s subject is {subject(query)!r}, not {said!r}.")


def move(to, query):
    """The messages of query (an s-expression, or a list of them) from the inbox to the folder `to`; the ids and
    subjects of those that moved, and why others didn't ("")."""
    # Only what did move loses its inbox tag: one whose file couldn't be moved stays where Mail shows it
    _, done, why = move_files(to, query, ["INBOX"])
    for batch in ids.batches(done):
        # Nor one that has a file left in an inbox (one of its two couldn't be moved): the tag is what shows it there
        notmuch("tag", "--query=sexp", "-inbox", "--", f"(and {batch} (not {IN_INBOX}))")
    return done, [subject(ids.message(i)) for i in done], why


def unarchive(terms):
    """What terms (s-expressions) find in Archive back to the inbox: as move(). One tagged but still in Archive goes
    too: an unarchive ended midway (a timeout, a kill) left it so, as the tag goes on before the move (#5847)."""
    def archived(which):
        return [i for q in ids.any_of(terms) for i in ids.printed(notmuch(
            "search", "--output=messages", "--exclude=false", "--query=sexp", f"(and {q} {ARCHIVED} {which})"))]
    found = list(dict.fromkeys(archived(f"(not {SHOWN})") + [i for i in archived(SHOWN) if half_back(i)]))
    done, why = sorting.to_inbox(found, "Archive", unread=False) if found else ([], "")
    return done, [subject(ids.message(i)) for i in done], why


def half_back(mid):
    """Whether an account has the message in Archive and not in its inbox, though another account's copy is in one: an
    unarchive ended between the two. Beside a copy in its own inbox, one in Archive is no leftover (Gmail's All Mail)."""
    files = files_of(mid)
    shown = {account_dir(f) for f in files if folder(f) == "INBOX"}
    return any(folder(f) == "Archive" and account_dir(f) not in shown for f in files)


def all_shown(terms):
    """Whether each of terms finds mail in the inbox."""
    return all(int(notmuch("count", "--exclude=false", "--query=sexp", f"(and {t} {SHOWN})")) for t in terms)


def summary(subjects):
    text = ", ".join(dict.fromkeys(f"“{s}”" for s in subjects))   # a thread's messages share one subject
    return text if len(text) <= SUBJECTS_MAX else text[:SUBJECTS_MAX - 1] + "…"


def main():
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    idents = [a for a in args if a != "--check"]
    if cmd not in ("archive", "unarchive", "delete") or not idents or ("--check" in args and cmd != "delete"):
        sys.exit("usage: inbox.py archive ID… | unarchive ID… | delete [--check] ID…")
    # Before anything else: an id that finds no message (or more than one) stops it all. Ids go as the database has
    # them (ids.exact): a notification's or archive's own may hold a `*`, a quote or no @ (#4713), and quoted they are
    # never a query
    terms = [ids.exact(i) for i in idents]
    # For Claude, the mail Access › Mail keeps from it stays where it is and is never named, in a subject or an id: a
    # thread's blocked messages are left out, and an id of nothing else is one that doesn't exist (blocked.visible)
    global BLOCK
    BLOCK = blocked.query(blocked.entries())
    terms = [blocked.visible(i, t, BLOCK) for i, t in zip(idents, terms)]
    if "--check" in args:
        check(idents, terms, json.loads(sys.stdin.read() or "{}").get("subjects") or [])
    # In batches: archive's undo gives every id it printed, more than one argument holds (#5829)
    if cmd == "unarchive":
        done, subjects, why = unarchive(terms)
    else:
        done, subjects, why = move("Archive" if cmd == "archive" else "Trash",
                                   [f"(and {q} {INBOX})" for q in ids.any_of(terms)])
    if not done and why:
        raise RuntimeError(why)
    if not done and not (cmd == "unarchive" and all_shown(terms)):
        where = "in Archive" if cmd == "unarchive" else "in the inbox"
        raise LookupError(f"Nothing moved: none of {', '.join(idents)} is {where}")
    if why and cmd == "unarchive":
        raise RuntimeError(f"Only {len(done)} moved back to the inbox: {why}")
    out = {"moved": len(done), "ids": done, "subjects": summary(subjects)}
    if why:
        out["failed"] = why
        print(f"Not all moved: {why}", file=sys.stderr)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"{os.path.basename(e.cmd[0])} failed: {(e.stderr or '').strip() or e.returncode}")
    except (LookupError, RuntimeError, ValueError) as e:
        sys.exit(str(e))
