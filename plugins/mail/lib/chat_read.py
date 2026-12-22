"""What Mail's own Claude reads by (mail_chat.py, #5133): mail_here, mail_find and mail_read, which no other session has.

The limits hold for one message of the user's, whatever Claude asks: HITS threads a search, THREADS threads read, THREAD
characters of one and CHARS of all. Past one it is told how much was left out, and the window says it too (chat_offer.window),
from what was counted here and not from what Claude tells. Spam and Trash are read only while the user has that folder on
show. Access › Mail's list (blocked.py) and its hidden codes (mask) hold as in every tool; text an HTML message hides from
its reader is left out (hidden_html.py)."""

import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import getaddresses
from pathlib import Path

import blocked
import browse
import compose
import folders
import hidden_html
import ids
import mail_chat
import mailnotes
import notesearch
from mail_chat import ChatError

sys.path.append(str(Path(__file__).resolve().parents[3] / "config" / "mcp"))
import mask  # noqa: E402  (after the path above)

HITS = 100            # threads one search gives
HITS_DEFAULT = 30
THREADS = 30          # threads read for one message of the user's
THREAD = 40_000       # characters of one thread's texts: the oldest are cut first
CHARS = 200_000       # characters read for one message of the user's
FINDS = 30            # searches for one message of the user's
NUMBERS = 10          # numbers in one search
KNOWN = 5000          # threads of a conversation remembered as found
CLOSED = ("Spam", "Trash")


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def started():
    """What is on show, and what this message of the user's has read so far (seen): call with mail_chat.alone()"""
    show = mail_chat.showing()
    if not show.get("turn"):
        raise ChatError("The user hasn't written anything here yet.")
    seen = mail_chat.load("seen")
    if seen.get("turn") != show["turn"]:
        seen = {"turn": show["turn"], "threads": [], "chars": 0, "left": 0, "finds": 0,
                "known": seen.get("known", {}), "read": seen.get("read", [])}
    return show, seen


def know(seen, found):
    """The threads (rows) of this conversation: only these can be read, proposed or answered. Their subjects and senders too,
    for the window to say where a link of Claude's leads"""
    for r in found:
        who = r["last"]["from"] if len(r["from"]) < 2 else ", ".join(r["from"])
        seen["known"][r["id"].removeprefix("thread:")] = {"subject": r["subject"], "from": who}
    seen["known"] = dict(list(seen["known"].items())[-KNOWN:])


def maildirs():
    return {k: a["maildir"] for k, a in compose.accounts().items()}


def closed(show):
    """The folders that aren't read: each account's Spam and Trash, but the one the user has on show"""
    here = (show.get("account"), show.get("folder"))
    return {f"{m}/{d}".lstrip("/") for a, m in maildirs().items() for d in CLOSED if (a, d) != here}


def scope(show, account):
    """The s-expression of the mail that may be read: the account's (or all's), but what is closed or blocked"""
    dirs = maildirs()
    if account != "all" and account not in dirs:
        raise ChatError(f"No account {account!r}: the accounts are {', '.join(dirs)}, or all")
    wanted = [m for a, m in dirs.items() if account in ("all", a)]
    terms = [] if "" in wanted else ["(or " + " ".join(f"(path (rx {ids.string('^' + re.escape(m) + '/')}))" for m in wanted) + ")"]
    terms += [f"(not (folder {ids.string(f)}))" for f in sorted(closed(show))]
    block = blocked.query(blocked.entries())
    return " ".join(terms + ([f"(not {block})"] if block else []))


def open_to(show, messages):
    """Those of a thread's messages that may be read: not blocked, not only in a closed folder, no deleted drafts"""
    block = blocked.query(blocked.entries())
    gone = blocked.among([m["id"] for m in messages], block)
    shut = closed(show)
    return [m for m in browse.by_date(messages) if m["id"] not in gone and not places(m) <= shut]


def places(m):
    """The folders a message's files are in: {"two/INBOX"}"""
    names = m.get("filename") or []
    found = (re.search(r"([^/]+/[^/]+)/(?:cur|new|tmp)/[^/]+$", f) for f in ([names] if isinstance(names, str) else names))
    tops = set(maildirs().values())
    return {(f.group(1) if f.group(1).split("/")[0] in tops else f.group(1).split("/")[1]) for f in found if f}


def messages_of(threads, show, body=False):
    """{thread: its messages that may be read, oldest first}, without their texts unless body"""
    with ThreadPoolExecutor(8) as pool:      # a command each: notmuch's JSON of several doesn't say which thread is which
        found = pool.map(lambda t: one_thread(t, show, body), threads)
        return {t: m for t, m in zip(threads, found) if m}


def one_thread(t, show, body):
    out = notmuch("show", "--format=json", "--entire-thread=true", "--exclude=false",
                  "--include-html" if body else "--body=false", "--query=sexp", f"(thread {ids.string(t)})")
    return open_to(show, browse.walk(json.loads(out or "[]"), []))


def own_addresses():
    return {a["address"].lower() for a in compose.accounts().values()}


def mine(m):
    return any(a.lower() in own_addresses() for _, a in getaddresses([m["headers"].get("From", "")]))


def newsletter(m):
    """Whether the message says it is a list's: its own header, read from its file"""
    names = m.get("filename") or []
    try:
        with open(names if isinstance(names, str) else names[0], "rb") as f:
            head = f.read(65536).split(b"\n\n")[0].split(b"\r\n\r\n")[0]
    except (OSError, IndexError):
        return False
    return bool(re.search(rb"(?im)^(list-unsubscribe|list-id):", head))


def row(t, messages):
    """A thread for Claude's list: what tells whether it is worth reading"""
    sent = [m for m in messages if "draft" not in m.get("tags", [])] or messages
    last, tags = sent[-1], {g for m in messages for g in m.get("tags", [])}
    return {"id": "thread:" + t, "subject": messages[0]["headers"].get("Subject", ""), "date": browse.when(last["timestamp"]),
            "from": list(dict.fromkeys(m["headers"].get("From", "") for m in sent))[:8], "messages": len(messages),
            "last": {"from": last["headers"].get("From", ""), "mine": mine(last)},
            "unread": "unread" in tags, "inbox": "inbox" in tags, "attachments": "attachment" in tags,
            "draft": "draft" in tags, "newsletter": newsletter(last),
            "folders": sorted(set().union(*(places(m) for m in messages)))}


def rows(threads, show):
    found = messages_of(threads, show)
    return [row(t, found[t]) for t in threads if t in found]


def here(_):
    """What is on show, and what became of Claude's proposals"""
    with mail_chat.alone():
        show, seen = started()
        wanted = list(dict.fromkeys([show["open"]] * bool(show["open"]) + show["picked"]))
        listed = {r["id"].removeprefix("thread:"): r for r in rows(wanted, show)}
        know(seen, listed.values())
        mail_chat.store("seen", seen)
        offers = mail_chat.load("offers").get("offers", [])
    dirs = maildirs()
    try:
        own = folders.listing(notmuch("config", "get", "database.path").strip())
    except OSError:
        own = {}
    return {"now": browse.when(time.time()), "account": show["account"], "folder": show["folder"],
            "search": show["search"], "open": listed.get(show["open"]),
            "picked": [listed[t] for t in show["picked"] if t in listed],
            "accounts": [{"id": k, "address": a["address"], "own_folders": own.get(k, [])}
                         for k, a in compose.accounts().items() if k in dirs],
            "proposals": [{"id": o["id"], "what": o["action"], "state": o["state"]} for o in offers[-10:]], "note": browse.NOTE}


# What would tell a search's answer of mail it may not give: {…} looks in all of a thread's messages, also blocked ones and
# Spam's; a number's start (4829*), a pattern of a subject or a list of numbers finds a hidden code piece by piece
PROBES = ((re.compile(r"[{}]"), "a query in a query ({…})"), (re.compile(r"\w*\d\w*\*"), "a star in a word with a digit: give the whole word"),
          (re.compile(r"\bsubject:\s*\"?/", re.I), "a pattern (/…/) for a subject: give its words"))


def find(args):
    query, limit = str(args.get("query") or "").strip(), max(1, min(int(args.get("limit") or HITS_DEFAULT), HITS))
    for probe, what in PROBES:
        if probe.search(query):
            raise ChatError("mail_find doesn't take " + what)
    if len(re.findall(r"\d{3,}", re.sub(r"\bdate:\S+", "", query))) > NUMBERS:
        raise ChatError(f"mail_find takes at most {NUMBERS} numbers in one search")
    with mail_chat.alone():
        show, seen = started()
        if seen["finds"] >= FINDS:
            raise ChatError(f"At most {FINDS} searches for one message of the user's: answer with what you have, and offer to go on")
        wide = ["--exclude=false"] if show["folder"] in CLOSED else []
        # "*" is all mail only as a whole query: as a part of one it finds nothing
        words = "" if query in ("", "*") else f"(infix {ids.string(notesearch.query(query))}) "
        asked = f"(and {words}{scope(show, args.get('account') or show['account'] or 'all')})"
        found = [t.removeprefix("thread:") for t in notmuch("search", "--output=threads", f"--limit={limit}", *wide,
                                                            "--query=sexp", asked).split()]
        total = int(notmuch("count", "--output=threads", *wide, "--query=sexp", asked).strip() or 0)
        out = rows(found, show)
        know(seen, out)
        seen["finds"] += 1
        mail_chat.store("seen", seen)
    return {"threads": out, "shown": len(out), "total": total, "note": browse.NOTE}


def text_of(m):
    """(the message's text as its reader sees it, how many characters it hides from them)"""
    parts, left = hidden_html.body(m.get("body", []))
    return unsecret(compose.plain_text(parts).strip()), left


def unsecret(text):
    """Codes and passwords hidden before anything is cut: half of a line doesn't say any more that it has a code (the
    server's mask comes after the cut). Access's choice leaves them in, as there"""
    try:
        options = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}")
    except ValueError:
        options = {}
    return text if isinstance(options, dict) and options.get("secrets") is True else mask.mask(text)


def whole(t, messages, room):
    """A thread with its texts, at most room characters of them, the newest kept"""
    out, notes = [], mailnotes.by_message()
    for m in messages:
        h, (text, left) = m["headers"], text_of(m)
        one = {"id": m["id"], "date": browse.when(m["timestamp"]), "from": h.get("From", ""), "to": h.get("To", ""),
               "cc": h.get("Cc", ""), "mine": mine(m), "unread": "unread" in m.get("tags", []),
               "draft": "draft" in m.get("tags", []), "subject": h.get("Subject", ""), "text": text,
               "attachments": browse.files(m.get("body", []), [])}
        if m["id"] in notes:       # the user's own (#5671); they take of the same room as the texts
            one["notes"] = [{"text": unsecret(n["text"]), "created": n["created"]} for n in notes[m["id"]]]
            room -= sum(len(n["text"]) for n in one["notes"])
        out.append(dict(one, hidden_text=left) if left else one)
    for one in reversed(out):
        cap = max(0, min(browse.TEXT_MAX, room))
        if len(one["text"]) > cap:
            one["text"], one["cut"] = one["text"][:cap], len(one["text"]) - cap
        room -= len(one["text"])
    return {"id": "thread:" + t, "subject": messages[0]["headers"].get("Subject", ""), "messages": out}


def read(args):
    asked = list(dict.fromkeys(str(i).removeprefix("thread:") for i in args.get("ids") or []))
    with mail_chat.alone():
        show, seen = started()
        strange = [i for i in asked if i not in seen["known"]]
        if strange or not asked:
            raise ChatError("Give ids of threads as mail_here or mail_find gave them in this conversation"
                            + (f", not {strange[0][:80]!r}" if strange else ""))
        had = {t["id"] for t in seen["threads"]}        # read for this message already: not a new one
        out, left = [], []
        for t in asked:
            room = CHARS - seen["chars"]
            if room <= 0 or t not in had and len(seen["threads"]) >= THREADS:
                left.append("thread:" + t)
                continue
            messages = messages_of([t], show, body=True).get(t)
            if not messages:
                out.append({"id": "thread:" + t, "gone": "It isn't there any more, or isn't yours to read"})
                continue
            one = whole(t, messages, min(THREAD, room))
            out.append(one)
            seen["chars"] += sum(len(m["text"]) + sum(len(n["text"]) for n in m.get("notes", [])) for m in one["messages"])
            if t not in had:
                had.add(t)
                seen["threads"].append({"id": t, "subject": one["subject"]})
            if t not in seen["read"]:
                seen["read"].append(t)
        seen["left"] += len(left)
        mail_chat.store("seen", seen)
    why = (f"At most {THREADS} threads and {CHARS} characters are read for one message of the user's. Say what you "
           "left unread, and offer to go on: their next message lets you read more.")
    return {"threads": out, **({"left_out": left, "left_out_why": why} if left else {}), "note": browse.NOTE}
