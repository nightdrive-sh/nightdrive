#!/usr/bin/env python3
"""Sorting by dragging: mail dropped into one of your own folders (folders.py) makes its sender's mail go there from
then on, and mail dragged out of it back to the inbox ends that. For Mail's drag, `m` and menu, and Claude's tools.

    sorting.py learn [--domain] ACCOUNT FOLDER ID…   a rule for each ID's sender (or with --domain their domain)
                                                     into FOLDER, then the sender's mail in the inbox, and the IDs'
                                                     own inbox messages, moved there
    sorting.py forget ACCOUNT ID…                    the rules that sort the IDs' senders, gone
    sorting.py undo [JSON]                           takes back a learn or forget: its output, or on stdin (long:
                                                     it names every message moved, past what an argument holds)

An ID is a message's id or a thread (ids.py). Its sender is the From of its newest message that isn't from one of
your addresses. Prints {"senders": [...], "added": [rules], "removed": [rules], "moved": [message ids],
"account": ID, "folder": FOLDER}: the undo's input. With "failed": why, some mail couldn't be moved. Failures: {"error": "..."}, exit status 1.

For Claude (NIGHTDRIVE_MCP=1), the mail Access › Mail keeps from it (blocked.py) is as if it weren't there: an ID of
nothing else isn't found, a thread's blocked messages give no sender, and none of it is moved or named.
"""

import json
import os
import subprocess
import sys

import blocked
import browse
import compose
import ids
import isync
import rules
from ids import notmuch
from move import move_files



def yours():
    """Your addresses: every account's, and notmuch's primary_email and other_email."""
    found = {a["address"].lower() for a in compose.accounts().values() if a.get("address")}
    for key in ("user.primary_email", "user.other_email"):
        out = subprocess.run(["notmuch", "config", "get", key], capture_output=True, text=True).stdout
        found |= {x.strip().lower() for x in out.replace(";", "\n").split("\n") if x.strip()}
    return found


def sender(term, mine):
    """The address of the newest message in what term finds that isn't from you, or ""."""
    shown = json.loads(notmuch("show", "--format=json", "--body=false", "--entire-thread=false", "--exclude=false",
                               "--query=sexp", term) or "[]")
    msgs = sorted(browse.walk(shown, []), key=lambda m: m.get("timestamp", 0), reverse=True)
    for m in msgs:
        a = rules.address(m["headers"].get("From", ""))
        if a and a not in mine:
            return a
    return ""


def tag(changes, mids, but=""):
    """Tags the messages mids, except those the s-expression `but` finds. One notmuch tag per change: with --query=sexp, notmuch 0.40 skips a message that has one of the tags being
    added already, so "-inbox +notified" left the inbox tag on mail that was notified before."""
    for change in changes:
        for query in ids.batches(mids):
            notmuch("tag", "--query=sexp", change, "--", f"(and {query} (not {but}))" if but else query)


def inbox_of(m):
    return f'(and (tag inbox) (path "{m}/INBOX/**"))'


def from_addresses(query, test):
    """The ids of the messages query finds whose From passes test (notmuch's from: search is by words, so each is
    checked against its header)."""
    shown = json.loads(notmuch("show", "--format=json", "--body=false", "--entire-thread=false", "--exclude=false",
                               "--query=sexp", query) or "[]")
    return [m["id"] for m in browse.walk(shown, []) if test(rules.address(m["headers"].get("From", "")))]


def visible(ident, block):
    """An ID's s-expression with the blocked mail left out (blocked.visible); block is None outside Claude's calls."""
    return blocked.visible(ident, ids.one(ident), block)


def unblocked(query, block):
    return f"(and {query} (not {block}))" if block else query


def move(ids_, m, to, back=False):
    """Messages to the account's folder `to` (from INBOX, or from `to` back to INBOX), tagged as moved by hand:
    ([the ids that moved], why others didn't or "")."""
    if not ids_:
        return [], ""
    src, dest = (to, "INBOX") if back else ("INBOX", to)
    try:
        _, done, why = move_files(dest, ids.batches(ids_), [f"{m}/{src}"], unread=True)
    except RuntimeError as e:
        done, why = [], str(e)
    # Only what moved (#4713): a file that couldn't be moved stays shown where it is. An undo tried again also tags
    # what the first try brought back but couldn't tag (#5840)
    tag_moved(list(dict.fromkeys(done + in_folder(ids_, m, dest))) if back else done, back)
    return done, why


def in_folder(ids_, m, folder):
    """Those of the messages that have a file in the account's folder."""
    where = f'(path "{m}/{folder}/**")'
    return [i for q in ids.batches(ids_) for i in ids.printed(
        notmuch("search", "--output=messages", "--exclude=false", "--query=sexp", f"(and {q} {where})"))]


def tag_moved(ids_, back=False):
    """The inbox tag of messages that moved, and no notification. One with a copy in another account's inbox keeps the
    tag, which is what shows it there (#4714)."""
    if back:
        tag(["+inbox"], ids_)
    else:
        tag(["-inbox"], ids_, but='(folder (rx "INBOX$"))')
    tag(["+notified"], ids_)


def account_dir(account):
    acc = compose.accounts().get(account)
    if not acc or not acc.get("maildir"):
        raise ValueError(f"No account {account}")
    return acc["maildir"]


def learn(account, folder, idents, by_domain):
    m = account_dir(account)
    root = isync.mail_root()
    if not os.path.isdir(os.path.join(root, m, folder, "cur")):
        raise ValueError(f"No folder {folder} in {account}")
    block = blocked.query(blocked.entries())
    terms = [visible(i, block) for i in idents]
    mine = yours()
    senders = list(dict.fromkeys(filter(None, (sender(t, mine) for t in terms))))
    if not senders:
        raise ValueError("No sender to sort by: these are your own messages")
    kind = "domain" if by_domain else "sender"
    values = list(dict.fromkeys(rules.domain(s) if by_domain else s for s in senders))
    added, removed = [], []
    for v in values:
        change = rules.add(account, folder, kind, v)
        added += change["added"]
        removed += change["removed"]
    # What is in the inbox now from them (and the IDs' own inbox messages) goes along
    current = rules.load()

    def covered(a):
        """Sorted into folder now, by one of the rules just made (a sender's own rule elsewhere wins: rules.match)"""
        if not a or rules.match(current, account, a) != folder:
            return False
        d = rules.domain(a)
        return any(d == v or d.endswith("." + v) for v in values) if by_domain else a in senders
    picked = from_addresses(f"(and {inbox_of(m)} (or {' '.join(terms)}))", lambda a: True)
    # notmuch's from: narrows it down first (by words: news@shop.fi, shop.fi in mail.shop.fi), covered() decides
    words = " ".join(f"(from {ids.string(v)})" for v in values)
    # The sender's other mail goes along, but not what Access › Mail keeps from Claude (tag:health, a To at bank.fi)
    theirs = from_addresses(unblocked(f"(and {inbox_of(m)} (or {words}))", block), covered)
    # The rules are made by now: mail that couldn't be moved is told beside them, so that they still have their undo
    done, why = move(list(dict.fromkeys(picked + theirs)), m, folder)
    return {"account": account, "folder": folder, "senders": senders, "added": added, "removed": removed,
            "moved": done, **({"failed": why} if why else {})}


def forget(account, idents):
    account_dir(account)
    mine = yours()
    block = blocked.query(blocked.entries())
    senders = list(dict.fromkeys(filter(None, (sender(visible(i, block), mine) for i in idents))))
    # Read, changed and written under the rules' lock (rules.py)
    gone = rules.remove_where(lambda r: any(rules.covering([r], account, s) for s in senders))
    return {"account": account, "folder": "", "senders": senders, "added": [], "removed": gone, "moved": []}


def undo(step):
    # Input that is no learn's or forget's output (none at all: a caller that lost it) must not say it undid (#5833).
    # A step whose lists are empty is one: its call changed nothing, and an error would stop the batch it is in
    if not isinstance(step, dict) or not any(isinstance(step.get(k), list) for k in ("added", "removed", "moved")):
        raise ValueError("Nothing to undo: give the output of the sort or the rule's removal")
    if step.get("moved"):
        account_dir(step["account"])     # an account that is gone fails before the rules change, not halfway
    rules.restore(step.get("added") or [], step.get("removed") or [])
    # Claude's undo gives back its own ids, but one it made up doesn't bring blocked mail into the inbox either
    hidden = blocked.among(step.get("moved") or [], blocked.query(blocked.entries()))
    moved = [i for i in step.get("moved") or [] if i not in hidden]
    if moved:
        _, why = move(moved, account_dir(step["account"]), step["folder"], back=True)
        notmuch("new", "--quiet", "--no-hooks")
        if why:
            raise RuntimeError(f"Not all came back to the inbox: {why}")
    return {"undone": True}


def line(out):
    """What happened, in a sentence (the notification of Claude's tool)"""
    if out.get("failed"):
        return f"{line({**out, 'failed': ''})}, but not all of it moved: {out['failed']}"
    if not out["added"] and not out["removed"]:
        return "Nothing changed"
    if not out["added"]:
        return "Mail from " + ", ".join(r.get("sender") or "all of " + r["domain"] for r in out["removed"]) + " comes to the inbox again"
    who = ", ".join(r.get("sender") or "all of " + r["domain"] for r in out["added"])
    more = f" ({len(out['moved'])} from the inbox too)" if out["moved"] else ""
    return f"Mail from {who} goes to {out['folder']} from now on{more}"


def main():
    args = sys.argv[1:]
    by_domain = "--domain" in args
    args = [a for a in args if a != "--domain"]
    if args[:1] == ["learn"] and len(args) >= 4:
        out = learn(args[1], args[2], args[3:], by_domain)
    elif args[:1] == ["forget"] and len(args) >= 3:
        out = forget(args[1], args[2:])
    elif args[:1] == ["undo"]:
        out = undo(json.loads(args[1] if len(args) > 1 else sys.stdin.read().strip() or "{}"))
    else:
        sys.exit(__doc__.split("\n\n")[1])
    if "added" in out:
        # The undo's whole input as one string, for Claude's tool (mcp.json mail_sort: its undo argv takes fields)
        out["step"] = json.dumps({k: out[k] for k in ("account", "folder", "added", "removed", "moved")}, ensure_ascii=False)
        out["line"] = line(out)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(json.dumps({"error": f"{os.path.basename(e.cmd[0])} failed: {(e.stderr or '').strip() or e.returncode}"}))
        sys.exit(1)
    except (ValueError, LookupError, RuntimeError, OSError) as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)
    except SystemExit as e:
        if not str(e).startswith("{"):
            raise
        print(e)
        sys.exit(1)
