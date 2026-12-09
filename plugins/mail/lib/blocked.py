#!/usr/bin/env python3
"""The mail Claude never gets: Settings › Claude › Access › Mail's list of senders, domains and tags (Dashboard
#1789). Claude's tools (mcp.json) run with NIGHTDRIVE_MCP=1 and the area's choices in NIGHTDRIVE_MCP_OPTIONS
({"blocked": ["maija@example.com", "bank.fi", "tag:health"]}); the terminal's commands don't, and give everything.

    an address    mail from it or to it (your replies quote it)
    a domain      the same for every address at it or under it (bank.fi, @bank.fi: also mail.bank.fi)
    tag:NAME      mail with that notmuch tag

The list becomes one notmuch query in its s-expression syntax, and what Claude asks is put in it as a subquery of its
own: `(and (infix "QUERY") (not BLOCKED))`. Glued as text, a query with a stray parenthesis or quote could open the
block up ("x) or (tag:bank"); as a subquery it can't reach outside itself.

    blocked.py notifications    Mail's notifications on stdin ([{summary, body, time}]): prints a list of true or
                                false, true for one of a blocked message (`nightdrive notifications` asks it for
                                Claude: the sender's name and subject would tell it what the block hides)
    blocked.py signals          Mail's signals on stdin ([{t, data}], mail.new and mail.sent: signal_emit.py): the
                                same list, for `nightdrive signals recent --for-claude` (signals_recent, #3756)
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime

from ids import string  # noqa: F401 (browse.py's too)
from notify import name

# One entry, as access.py checks it (config/mcp/areas.py has the same pattern): nothing that could leave its string
ENTRY = re.compile(r'(?:tag:[^\s"()\\]{1,100}|(?:[^\s"()\\@<>]{0,64}@)?[^\s"()\\@<>.]{1,63}(?:\.[^\s"()\\@<>.]{1,63})+)')
SLACK = 3 * 86400   # seconds before a notification's time its message may be dated (notify.py announces 2 days back)


def entries():
    """The list, for Claude's calls only; [] in a terminal. One that isn't an entry fails: the block isn't guessed at."""
    if os.environ.get("NIGHTDRIVE_MCP") != "1":
        return []
    try:
        listed = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}").get("blocked") or []
    except (ValueError, AttributeError):
        raise ValueError("Access's list of blocked mail can't be read: nothing is shown")
    bad = [e for e in listed if not isinstance(e, str) or not ENTRY.fullmatch(e)]
    if bad:
        raise ValueError(f"Access's list of blocked mail has {bad[0]!r}, which isn't an address, a domain or "
                         "tag:NAME: nothing is shown")
    return listed


def query(listed):
    """The s-expression that finds the blocked mail; None for an empty list."""
    terms = []
    for e in listed:
        if e.startswith("tag:"):
            terms.append(f"(tag {string(e[4:])})")
        else:
            # A phrase of the address: example.com matches anything@example.com and @mail.example.com too
            who = string(e.lstrip("@"))
            terms += [f"(from {who})", f"(to {who})"]
    return f"(or {' '.join(terms)})" if terms else None


def tags(listed):
    return {e[4:] for e in listed if e.startswith("tag:")}


def without(infix, blocked):
    """An infix query (Claude's, or a thread's) as an s-expression that leaves the blocked mail out."""
    return f"(and (infix {string(infix)}) (not {blocked}))"


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def among(ids, blocked):
    """Which of these message ids are blocked mail."""
    if not ids or not blocked:
        return set()
    found = notmuch("search", "--output=messages", "--exclude=false", "--query=sexp",
                    f"(and (or {' '.join(f'(id {string(i)})' for i in ids)}) {blocked})")
    return {line.removeprefix("id:") for line in found.split()}


def visible(ident, term, block, what="message or thread"):
    """An id's s-expression (ids.py) with the blocked mail left out, for a command that acts on what it finds: a
    thread's blocked messages are left alone, and an id the list hides all of is as if it weren't there, with
    ids.single's answer, so Claude can't tell a blocked message from one that doesn't exist (save.message)."""
    if not block:
        return term
    narrowed = f"(and {term} (not {block}))"
    if not int(notmuch("count", "--exclude=false", "--query=sexp", narrowed).strip() or 0):
        raise LookupError(f"No {what} {ident} (it may have been deleted, or not synced yet)")
    return narrowed


def walk(nodes, out):
    for n in nodes:
        if isinstance(n, dict) and "headers" in n:
            out.append(n)
        elif isinstance(n, list):
            walk(n, out)
    return out


def notifications(rows, blocked):
    """For each of Mail's notifications, whether its message is blocked mail: notify.py shows the sender's name and the
    subject, so a blocked message with both the same is it. A name and subject a message that isn't
    blocked shares go too: better one notification too few than one of mail the user kept from Claude."""
    if not blocked or not rows:
        return [False] * len(rows)
    # Found by their subjects, a phrase each; one without words (none, "!!!") by the time instead, which an older
    # history's rows don't have: then all the blocked mail is read
    by_time = [r for r in rows if not re.search(r"\w", r.get("body", "")) or r.get("body") == "(no subject)"]
    terms = [f"(subject {string(b)})" for b in sorted({r.get("body", "") for r in rows if r not in by_time})]
    if by_time:
        since = max(0, min(int(r.get("time") or 0) for r in by_time) - SLACK)
        terms.append(f"(infix {string(f'date:@{since}..')})")
    out = notmuch("show", "--format=json", "--body=false", "--entire-thread=false", "--exclude=false",
                  "--query=sexp", f"(and {blocked} (or {' '.join(terms)}))")
    seen = {(name(m["headers"].get("From", "")), m["headers"].get("Subject", "") or "(no subject)")
            for m in walk(json.loads(out or "[]"), [])}
    return [(r.get("summary", ""), r.get("body", "")) in seen for r in rows]


def addressed(data, listed):
    """Whether a signal's from or to names a listed address or domain: what notmuch can't tell (a message gone)."""
    text = f" {data.get('from', '')} {data.get('to', '')} ".lower()
    for e in listed:
        e = e.lower().lstrip("@")
        if e.startswith("tag:"):
            continue
        if ("@" in e and e in text) or re.search(r"[@.]" + re.escape(e) + r"\b", text):
            return True
    return False


def signals(rows, listed):
    """For each of Mail's signals, whether it is of blocked mail: by its message's id in notmuch (tags, addresses as
    blocked mail is found everywhere), and by its own from and to."""
    blocked = query(listed)
    if not blocked or not rows:
        return [False] * len(rows)
    mids = [str((r.get("data") or {}).get("id") or "") for r in rows]
    hit = among([m for m in mids if m], blocked)
    return [m in hit or addressed(r.get("data") or {}, listed) for r, m in zip(rows, mids)]


def seconds(when):
    """A notification's time (ISO 8601, `nightdrive notifications list --json`) as seconds; 0 if it has none."""
    try:
        return int(datetime.fromisoformat(when).timestamp())
    except (TypeError, ValueError):
        return 0


def main():
    if sys.argv[1:] == ["signals"]:
        return print(json.dumps(signals(json.loads(sys.stdin.read() or "[]"), entries())))
    if sys.argv[1:] != ["notifications"]:
        sys.exit("usage: blocked.py notifications|signals < JSON")
    rows = [{**r, "time": seconds(r.get("time"))} for r in json.loads(sys.stdin.read() or "[]")]
    print(json.dumps(notifications(rows, query(entries()))))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"notmuch failed: {(e.stderr or '').strip() or e.returncode}")
    except ValueError as e:
        sys.exit(str(e))
