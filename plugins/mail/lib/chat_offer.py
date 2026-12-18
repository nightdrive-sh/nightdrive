"""What Mail's own Claude proposes (mail_chat.py, #5133): threads to archive, move or mark (mail_propose), and a reply
(mail_reply). Nothing here changes the mail or makes a draft: a proposal is a file the window shows as a card
(app/ClaudeOffers.qml), and the user's press there does it.

A message that has talked Claude over can only fill such a card, so the card tells what is true of the mail, not what Claude
says of it: the senders, subjects and dates are read from the index here, and only threads found in this conversation go in
one. The messages are fixed as it is made, so what comes into a thread later stays. Never to Trash or Spam.

A reply's receivers are the mail's own. Any other is `outside`: one Claude adds, also when the thread has it (anyone can
write into a thread, or put an address in its Cc, to have it there), and a Reply-To address nobody in the thread writes from.
The card and the writing window show it as such, and sending asks once more (app/Strangers.qml)."""

import json
import re
import secrets
import sys
import time
from email.utils import getaddresses
from pathlib import Path

import blocked
import chat_read
import compose
import folders
import ids
import mail_chat
import recipients
import redraft
from mail_chat import ChatError

sys.path.append(str(Path(__file__).resolve().parents[3] / "config" / "mcp"))
import mask  # noqa: E402  (after the path above)

MOST = 100            # threads in a proposal
MESSAGES = 1000       # and messages in all of them
OPEN = 10             # proposals waiting at once: the oldest goes
BODY = 4000           # characters of a reply
ADDED = 5             # receivers Claude may add
MARKS = 300           # replies whose added receivers are remembered
KEPT = ("Sent", "Drafts", *chat_read.CLOSED)        # no message moves out of these
ADDRESS = re.compile(r"[^\s@<>()\[\]\\,;:\"]{1,64}@[^\s@<>()\[\]\\,;:\"]{1,255}")


def put(offer, replaces=""):
    """The proposal among those that wait, in the place of the one it replaces. With mail_chat.alone()"""
    offers = mail_chat.load("offers").get("offers", [])
    if replaces and not any(o["id"] == replaces and o["state"] == "open" for o in offers):
        raise ChatError(f"No proposal {replaces!r} waits: the user has answered it, or it isn't there. Propose without replaces.")
    for o in offers:
        if o["id"] == replaces:
            o["state"] = "replaced"
    offer.update(id=secrets.token_hex(4), state="open", made=int(time.time()))
    offers.append(offer)
    waiting = [o for o in offers if o["state"] == "open"]
    for o in waiting[:-OPEN]:
        o["state"] = "dismissed"
    # An answered one is only named to Claude (mail_here): its threads and texts needn't stay on the disk
    short = [o if o["state"] == "open" else {k: o[k] for k in ("id", "action", "state", "made")} for o in offers[-50:]]
    mail_chat.store("offers", {"offers": short})
    return offer["id"]


def place(m, action, to):
    """Where the message is that the proposal moves or marks: "two/INBOX", or "" when there is nothing to do to it"""
    tags, where = m.get("tags", []), sorted(chat_read.places(m))
    if action in ("read", "unread"):
        return where[0] if where and ("unread" in tags) == (action == "read") and "draft" not in tags else ""
    if action == "archive":
        return next((f for f in where if f.split("/")[-1] == "INBOX"), "") if "inbox" in tags else ""
    return next((f for f in where if f.split("/")[-1] not in (*KEPT, to)), "") if "draft" not in tags else ""


def target(args, action, accounts):
    """The folder a move goes to, as the account has it: the inbox, Archive or one of the user's own"""
    if action != "move":
        return ""
    want = str(args.get("folder") or "").strip()
    fixed = {"inbox": "INBOX", "archive": "Archive"}
    if want.lower() in fixed:
        return fixed[want.lower()]
    own = folders.listing(chat_read.notmuch("config", "get", "database.path").strip())
    for a in accounts:
        if want not in own.get(a, []):
            raise ChatError(f"No folder {want!r} in {a}: move takes INBOX, Archive or one of the user's own folders there "
                            f"({', '.join(own.get(a, [])) or 'none'})")
    return want


def propose(args):
    action = args.get("action")
    if action not in ("archive", "move", "read", "unread"):
        raise ChatError("action is archive, move, read or unread")
    threads = list(dict.fromkeys(str(i).removeprefix("thread:") for i in args.get("ids") or []))
    if not threads or len(threads) > MOST:
        raise ChatError(f"Give 1–{MOST} threads, not {len(threads)}")
    with mail_chat.alone():
        show, seen = chat_read.started()
        strange = [t for t in threads if t not in seen["known"]]
        if strange:
            raise ChatError(f"{strange[0][:80]!r} isn't a thread found in this conversation: nothing proposed")
        found = chat_read.messages_of(threads, show)
        maildirs = {m: a for a, m in chat_read.maildirs().items()}
        accounts = {maildirs.get(f.split("/")[0], "") for m in found.values() for x in m for f in chat_read.places(x)} - {""}
        to = target(args, action, sorted(accounts))
        listed, skipped = [], []
        for t in threads:
            messages = [{"id": m["id"], "place": where} for m in found.get(t, []) if (where := place(m, action, to))]
            if not messages:
                skipped.append("thread:" + t)
                continue
            r = chat_read.row(t, found[t])
            listed.append({"thread": t, "subject": r["subject"], "from": r["from"],
                           "date": found[t][-1]["timestamp"], "messages": messages})
        if not listed:
            raise ChatError("Nothing to propose: none of these has anything to " + action + " (not in the inbox, marked "
                            "so already, or gone)")
        count = sum(len(x["messages"]) for x in listed)
        if count > MESSAGES:
            raise ChatError(f"{count} messages are more than one proposal takes ({MESSAGES}): propose fewer threads")
        oid = put({"action": action, "to": to, "threads": listed}, str(args.get("replaces") or ""))
    return {"proposal": oid, "threads": len(listed), **({"left_out": skipped, "left_out_why": "nothing to do to them"} if skipped else {}),
            "note": "Nothing has been done: the user sees the threads in a card and accepts it, or not."}


def clean(text):
    """A reply's text with nothing in it that its reader wouldn't see: no invisible characters, and no run of blanks that
    would push a line out of sight"""
    text = mask.visible(text).replace("\t", " ")
    text = "\n".join(re.sub(r"(?<=\S)\s{4,}(?=\S)", " ", line).rstrip() if len(line) - len(line.lstrip()) <= 8
                     else " ".join(line.split()) for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def people(messages):
    """The addresses a thread's messages came from or went to, and the user's own. Not a draft's: one saved with an address
    Claude added would make it the thread's"""
    lists = [m["headers"].get(k, "") for m in messages if "draft" not in m.get("tags", []) for k in ("From", "To", "Cc")]
    return {a.lower() for _, a in getaddresses(lists) if a} | chat_read.own_addresses()


def receivers(value, known):
    pairs, bad = recipients.parse(value)
    if bad:
        raise ChatError(f"{bad[0][:80]!r} isn't an address")
    return [{"name": n, "address": a, "outside": a.lower() not in known} for n, a in pairs]


def reply(args):
    mid, text = str(args.get("message") or ""), clean(str(args.get("body") or ""))
    added = [str(a).strip() for a in args.get("add") or []]
    if not text or len(text) > BODY:
        raise ChatError(f"A reply's text is 1–{BODY} characters, not {len(text)}")
    if len(added) > ADDED or not all(ADDRESS.fullmatch(a) for a in added):
        raise ChatError(f"add takes at most {ADDED} bare addresses (maija@example.com)")
    with mail_chat.alone():
        show, seen = chat_read.started()
        t = chat_read.notmuch("search", "--output=threads", "--exclude=false", "--query=sexp", ids.message(mid)).strip()
        t = t.removeprefix("thread:")
        if not mid or t not in seen["read"]:
            raise ChatError("message is the id of one message of a thread read with mail_read in this conversation")
        messages = chat_read.messages_of([t], show).get(t, [])
        if not any(m["id"] == mid and "draft" not in m.get("tags", []) for m in messages):
            raise ChatError("That message isn't there to answer (it may be a draft, or gone)")
        r = compose.reply(mid, bool(args.get("all")))
        known = people(messages)
        to, cc = receivers(r["to"], known), receivers(r["cc"], known)
        have = {p["address"].lower() for p in to + cc}
        # Only To and Cc are ever written to: Mail shows no Bcc, so none is taken
        cc += [{"name": "", "address": a, "outside": True, "added": True} for a in dict.fromkeys(added) if a.lower() not in have]
        fields = {"to": line(to), "cc": line(cc), "subject": r["subject"], "body": text + r["body"], "account": r["account"],
                  "in_reply_to": r["in_reply_to"], "references": r["references"]}
        outside = [p["address"] for p in to + cc if p["outside"]]
        drafts = [d for d in redraft.answering(mid) if not blocked.among([d], blocked.query(blocked.entries()))]
        oid = put({"action": "reply", "thread": t, "message": mid, "subject": r["subject"], "to": to, "cc": cc, "text": text,
                   "fields": fields, "outside": outside, "quotes": any(x.startswith(">") for x in r["body"].split("\n")), "drafts": len(drafts),
                   # What the text may hold of others: the user is told how many threads Claude had read by then
                   "others": len([x for x in seen["read"] if x != t])}, str(args.get("replaces") or ""))
        mark(mid, outside)
    return {"proposal": oid, "to": [p["address"] for p in to], "cc": [p["address"] for p in cc], "user_is_warned_of": outside,
            **({"drafts": f"{len(drafts)} of the user's drafts already answer this message: tell them"} if drafts else {}),
            "note": "Not saved and not sent: the user sees it in a card, opens it in the writing window and sends it, or not."}


def line(listed):
    return ", ".join(recipients.shown(p["name"], p["address"]) for p in listed)


def mark(mid, outside):
    """Remembers the receivers from outside of the reply to a message, so a draft of it taken up again is shown so too"""
    marks = mail_chat.load("marks").get("marks", [])
    had = next((m for m in marks if m["message"] == mid), {"outside": []})
    every = list(dict.fromkeys(had["outside"] + outside))
    if every:
        mail_chat.store("marks", {"marks": ([m for m in marks if m["message"] != mid] + [{"message": mid, "outside": every}])[-MARKS:]})


def outside(mid):
    return {"outside": next((m["outside"] for m in mail_chat.load("marks").get("marks", []) if m["message"] == mid), [])}


def window():
    """What the window shows: the proposals that wait, what was read for the last message, and the threads found (threads:
    their subjects and senders, by id)"""
    with mail_chat.alone():
        seen = mail_chat.load("seen")
        offers = [o for o in mail_chat.load("offers").get("offers", []) if o["state"] == "open"]
        now = mail_chat.load("showing").get("turn") == seen.get("turn")
    return {"offers": offers, "threads": seen.get("known", {}), "read": {"threads": seen.get("threads", []) if now else [], "left": seen.get("left", 0) if now else 0}}


def settle(oid, state):
    if state not in ("accepted", "dismissed"):
        raise ChatError("accepted or dismissed")
    with mail_chat.alone():
        offers = mail_chat.load("offers").get("offers", [])
        hit = next((o for o in offers if o["id"] == oid and o["state"] == "open"), None)
        if hit:
            offers[offers.index(hit)] = {"id": oid, "action": hit["action"], "state": state, "made": hit["made"]}
            mail_chat.store("offers", {"offers": offers})
    if hit and state == "accepted":
        told(hit)
    return {"settled": bool(hit)}


def told(offer):
    """A reply taken into the writing window, a card where it was accepted (#5471): its thread and the message it
    answers, which the window opens it by (MailClaude.itemLook). Threads archived, moved or marked add nothing: none"""
    if offer["action"] != "reply":
        return
    ref = json.dumps(["reply", offer["thread"], offer["message"]], ensure_ascii=False)
    mail_chat.claude_chat.added(mail_chat.KEY, [(ref, offer["subject"] or "(no subject)")])     # only a card
