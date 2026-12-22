#!/usr/bin/env python3
"""Claude's tool mail_note (#5671): adds, edits or deletes one of your notes on a message (mailnotes.py), each time only
once you allow it on Nightdrive's card.

    claude_note.py card --action=… [--id=…] [--note=…] [--text=…]    what the card shows, as JSON
    claude_note.py run                 does it: {action, id, note, text} as JSON on stdin
    claude_note.py undo STEP           takes it back, given the step run printed

action is add (id, a message's or a thread's: its newest message, and text), edit (note, text) or delete (note).
- What the card showed must still be so when it runs (NIGHTDRIVE_MCP_CARD): a note you changed meanwhile, or a thread's
  newer message, stops it. An undo, too, touches the note only while it is as Claude left it.
- A note on mail Access › Mail keeps from Claude (blocked.py) is, like the mail, as if it weren't there.
- Codes and passwords in a note come to Claude hidden (mask.py). An edit that writes such a "[code hidden]" where the
  note has the code itself is refused, as the code would be lost.
Failures go to stderr with exit status 1.
"""

import argparse
import json
import os
import re
import subprocess
import sys

import blocked
import ids
import mailnotes

HIDDEN = re.compile(r"\[[^\[\]\n]{0,40}hidden\]|••••")     # what mask.py leaves in a text
NEEDS = {"add": {"id", "text"}, "edit": {"note", "text"}, "delete": {"note"}}


def block():
    return blocked.query(blocked.entries())


def shown(ident):
    """The messages ident names that Claude may see: not found, in the same words, when there are none."""
    what = "message or thread" if ident.startswith("thread:") else "message"
    blocked.visible(ident, ids.exact(ident), block(), what)
    msgs = mailnotes.messages_of(ident)
    gone = blocked.among([m["id"] for m in msgs], block())
    return [m for m in msgs if m["id"] not in gone]


def note_of(note):
    """The note, and its message or None when that is no longer here. With a block list, a note whose message is gone
    isn't given either: whose it was can't be told any more."""
    d = mailnotes.existing(note)
    try:
        return d, next(iter(shown(d["message"])), None)
    except LookupError:
        if block():
            raise LookupError(f"The note {note} isn't there any more") from None
        return d, None


def target(ident):
    msgs = [m for m in shown(ident) if "draft" not in m.get("tags", [])]
    if not msgs:
        raise ValueError("A draft can't have a note: it becomes another message each time it is saved")
    return msgs[-1]


def named(message):
    if not message:
        return "A message that isn't here any more"
    h = message.get("headers", {})
    return f"{h.get('Subject') or '(no subject)'}\n{h.get('From', '')}\n{h.get('Date', '')}".strip()


def look(args):
    """(the card's rows, the message a new note goes on, the note as it is) of a call, after checking it."""
    action = args.get("action")
    if action not in NEEDS:
        raise ValueError("action is add, edit or delete")
    given = {k for k in ("id", "note", "text") if args.get(k) is not None}
    if given != NEEDS[action]:
        raise ValueError(f"{action} takes {' and '.join(sorted(NEEDS[action]))}, nothing else")
    text = mailnotes.clean(args["text"]) if "text" in given else None
    if action == "add":
        message = target(args["id"])
        return {"On the message": named(message)}, message["id"], None
    note, message = note_of(args["note"])
    if text is not None and set(HIDDEN.findall(text)) - set(HIDDEN.findall(note["text"])):
        raise ValueError("The new text has a part hidden from you (as [code hidden]) in place of what the note really "
                         "says, which would be lost: leave this note as it is, or add one beside it")
    return {"On the message": named(message), "The note now": note["text"]}, None, note


def line(done, text):
    """The notification's line, which undo_change gives Claude as it is: so only a text Claude wrote itself, never a
    deleted note's, which may have a code it saw hidden."""
    first = text.split("\n")[0]
    return f"{done} a note in Mail: {first[:200]}"      # the notification cuts it to its length


def run(args):
    rows, message, old = look(args)
    said = json.loads(os.environ.get("NIGHTDRIVE_MCP_CARD") or "null")
    if said is not None and said != rows:
        raise ValueError("The note or its thread changed while the card was on screen: nothing was done. Read the "
                         "thread again")
    action = args["action"]
    if action == "add":
        new = mailnotes.add(message, args["text"])
        step, words = {"undo": "add", "note": new["id"], "was": new["text"]}, line("Wrote", new["text"])
    elif action == "edit":
        new = mailnotes.edit(old["id"], args["text"], old["text"])
        step = {"undo": "edit", "note": new["id"], "was": new["text"], "text": old["text"]}
        words = line("Changed", new["text"])
    else:
        new = mailnotes.delete(old["id"], old["text"])
        step, words = {"undo": "delete", "note": new}, "Deleted a note in Mail"
    return {"action": action, "note": new["id"], "message": new["message"], "line": words,
            "step": json.dumps(step, ensure_ascii=False)}


def undo(step):
    s = json.loads(step)
    if s["undo"] == "add":
        d = mailnotes.delete(s["note"], s["was"])
    elif s["undo"] == "edit":
        d = mailnotes.edit(s["note"], s["text"], s["was"])
    else:
        d = mailnotes.restore(s["note"])
    return {"note": d["id"], "message": d["message"]}


def main(argv):
    p = argparse.ArgumentParser(prog="nightmail claude-note")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("card")
    for name in ("action", "id", "note", "text"):
        c.add_argument(f"--{name}")
    sub.add_parser("run")
    sub.add_parser("undo").add_argument("step")
    a = p.parse_args(argv)
    if a.cmd == "card":
        out = look(vars(a))[0]
    else:
        out = run(json.load(sys.stdin)) if a.cmd == "run" else undo(a.step)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except subprocess.CalledProcessError as e:
        sys.exit(f"notmuch failed: {(e.stderr or '').strip() or e.returncode}")
    except (LookupError, ValueError, OSError) as e:
        sys.exit(str(e))
