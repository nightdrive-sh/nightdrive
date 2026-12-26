"""What the conversation beside the open note (note_chat.py, #5131) reads and changes it by: its tools notes_open and
notes_edit, which no other session has (mcp.json's env); and notes_correct, every session's, for a note that isn't open.

    notes current [--json]                      the note on show as the user last wrote: its text under the title, rev
                                                (what a change of it is checked against), the selection, the cursor
    notes change [--json]                       {note, rev, and one of edits, selected (with selection,
                                                its id), text} on stdin: the note changed, in one write
    notes correct [--json]                      {note, rev, edits} on stdin: places of any note changed, rev being
                                                notes read --json's (#6069)
    notes unchange [--json] --expect MD5 ID BACK   a change's undo, while the note is still as it left it

Nothing of the user's is written over: only a note that was on show as they wrote may be changed, only while its file is
the text the rev is of, and what they type meanwhile in the window is its own to settle (Keep mine, Keep theirs). Its
title stays: a new one is notes_rename's, which names the file too. Claude reads the text with its codes hidden
(config/mcp/mask.py), so a change that would write such a mark over what it hides is refused.
"""

import json
import os
import re
import secrets
import sys
from collections import Counter
from pathlib import Path

import note_chat
import rename
import store
from store import NoteError

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/mcp"))
import mask  # noqa: E402  (after the path above)

BACKS = 100           # as many as the log of changes keeps (config/mcp/changes.py): the texts before the last changes, kept for their undo
AROUND = 80           # characters on each side that tell where the cursor is
HIDDEN = re.compile(r"\[[^\[\]\n]{0,40}hidden\]|•••• ?\d*")      # mask.py's marks
BACK = re.compile(r"[0-9a-f]{16}")


def read(nid):
    """(its file, its whole text): one that isn't UTF-8 can't be written back as it was, so it isn't changed"""
    p = store.path_of(nid)
    try:
        return p, p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise NoteError(f"{nid} isn't UTF-8 text, so it can't be read or changed here.")


def under_title(text):
    """Where the text under the note's heading begins, the blank lines after it passed (the window shows it so too)"""
    _, head, _, rest = rename.split_head(text)
    if not head:
        return 0
    return len(text) - len(re.sub(r"\A(?:[ \t\r]*\n)+", "", rest))


def selected(state, text):
    """(start, end) of the selection in the text now, or None: where it was, else the place of its words, when they were
    nowhere else in the text it was made in and aren't now (a like line the user didn't select must not become it)"""
    if not state.get("selection"):
        return None
    start, end, words, once = state["selection"]
    if words and text[start:end] == words:
        return start, end
    return (text.index(words), text.index(words) + len(words)) if once and text.count(words) == 1 else None


def selection_id(state):
    """Names this selection to notes_edit: a line sent while a turn runs brings another, which that turn hasn't read"""
    return store.digest(json.dumps([state["note"], *state["selection"][:3]]))[:12]


def hidden_body(text):
    """The text under the title as Claude may see it. Masked whole, as the title may be what tells a code ("Bank PIN")"""
    masked = mask.mask(text)
    return masked[under_title(masked):] if under_title(text) else masked


def current():
    state = note_chat.showing()
    nid = state.get("note")
    if not nid:
        return {"note": None, "about": "No note is open in the window."}
    p, text = read(nid)
    at = under_title(text)
    # A piece given apart must be in the whole as hidden: "4821" alone isn't known for a PIN
    body = hidden_body(text)
    out = {"note": nid, "title": store.title_of(p, text), "rev": store.digest(text), "text": body, "selection": None}
    span = selected(state, text)
    if state.get("lost") or state.get("selection") and not span:
        out["selection_lost"] = True
    elif span:
        words = text[max(span[0], at):span[1]]
        out["selection"] = {"id": selection_id(state), "text": words} if words in body else {"hidden": True}
    pos = state.get("cursor")
    if pos is not None and not span and at <= pos <= len(text):
        before, after = text[max(at, pos - AROUND):pos], text[pos:pos + AROUND]
        if before + after in body:
            out["cursor"] = {"before": before, "after": after}
    if state.get("conflict"):
        out["conflict"] = "The user hasn't settled two versions of it (Keep mine, Keep theirs): it can't be changed until then."
    return out


def edited(body, edits, seen=None):
    """The body with each edit's old text, found exactly once, replaced by its new. seen: the body as Claude may see it;
    an old with a hidden place's own characters is not found, so trying numbers doesn't tell a code"""
    if not isinstance(edits, list) or not edits:
        raise NoteError("edits is a list of {old, new}.")
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict) or not isinstance(e.get("old"), str) or not isinstance(e.get("new"), str) or not e["old"]:
            raise NoteError(f"Edit {i} needs old (text that is in the note) and new.")
        found = body.count(e["old"])
        if found and seen and e["old"] not in seen(body):
            found = 0
        if found != 1:
            raise NoteError(f"Nothing was changed: edit {i}'s old is in the note {found} times, and it must be there once, "
                            "word for word" + (". Give more of the text around it." if found else ", not a hidden place in it."))
        body = body.replace(e["old"], e["new"])
    return body


def marks(text):
    return Counter(HIDDEN.findall(mask.mask(text)))


def guarded(old, new, head):
    """Refuses a text that has more of the marks that hide something than the note itself has written in it, and one
    without a place they hide: Claude can't know what it took out. Also when only the word that tells it is a code went"""
    for m in set(HIDDEN.findall(new)):
        if new.count(m) > old.count(m):
            raise NoteError(f"Nothing was changed: {m} would be written over what it hides from you. Change the text around "
                            "that place with edits, and leave it as it is.")
    gone = marks(head + old) - marks(head + new)
    if gone:
        raise NoteError(f"Nothing was changed: that takes out {', '.join(gone)}, a place hidden from you, or the words that "
                        "tell what it is. Change the text around it with edits; the user can take it out themselves.")


def change(asked):
    ways = [w for w in ("edits", "selected", "text") if w in asked]
    if len(ways) != 1:
        raise NoteError("Give one of edits, selected and text.")
    state, nid = note_chat.showing(), asked.get("note", "")
    if nid not in state.get("recent", []):
        raise NoteError(f"{nid} hasn't been open in the window in this conversation, so it isn't changed here: the user opens "
                        "it and asks. notes_append can add to its end.")
    if state.get("conflict") and nid == state.get("note"):
        raise NoteError("The user hasn't settled two versions of this note (Keep mine, Keep theirs): ask them to first.")
    _, text = read(nid)
    if store.digest(text) != asked.get("rev"):
        raise NoteError(f"{nid} has changed since you read it, so nothing was changed: notes_open gives it as it is now.")
    at = under_title(text)
    head, body = text[:at], text[at:]
    crlf = windows_ends(body)
    plain = (lambda s: s.replace("\r\n", "\n")) if crlf else (lambda s: s)
    if ways == ["edits"]:
        new = edited(plain(body), asked["edits"], lambda b: hidden_body(plain(head) + b))
    elif ways == ["selected"]:
        span = selected(state, text) if nid == state.get("note") else None
        if not span or span[0] < at:
            raise NoteError("Nothing was changed: there is no selection in this note now. Ask the user which part they mean.")
        if asked.get("selection") != selection_id(state):
            raise NoteError("Nothing was changed: the user has something else selected now than what you read (selection is "
                            "its id). notes_open gives it; for the earlier place, use edits.")
        new = plain(text[at:span[0]]) + asked["selected"] + plain(text[span[1]:])
    else:
        new = untitled(asked["text"], head)
    done = finish(nid, text, at, new, asked["rev"])
    if ways == ["selected"]:
        note_chat.select(state["selection"], span[0], len(done.pop("body")) - len(body) + span[1], done.pop("whole"))
    return {k: v for k, v in done.items() if k not in ("body", "whole")}


def correct(asked):
    """Places of a note that needn't be open (#6069), by the rev its reader got: one write, the title left as it is. The
    hidden places are guarded only while Claude gets them hidden (Access's choice for codes)"""
    if "edits" not in asked:
        raise NoteError("correct takes {note, rev, edits}.")
    nid = store.note_id(store.find(asked.get("note", "")))
    _, text = read(nid)
    if store.digest(text) != asked.get("rev"):
        raise NoteError(f"{nid} has changed since you read it, so nothing was changed: notes_read gives it as it is now.")
    at = under_title(text)
    head, body = text[:at], text[at:]
    if windows_ends(body):
        head, body = head.replace("\r\n", "\n"), body.replace("\r\n", "\n")
    hides = not shows_secrets()
    new = edited(body, asked["edits"], (lambda b: hidden_body(head + b)) if hides else None)
    done = finish(nid, text, at, new, asked["rev"], hides)
    return {k: v for k, v in done.items() if k not in ("body", "whole")}


def windows_ends(body):
    """Whether all its lines end in \\r\\n: Claude writes \\n, and such a note keeps its own"""
    return "\r\n" in body and "\n" not in body.replace("\r\n", "")


def shows_secrets():
    """Whether Access gives Claude codes and passwords as they are (run.environment's choices)"""
    try:
        return json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}").get("secrets") is True
    except (ValueError, AttributeError):
        return False


def title_kept(who, title):
    """Refuses a new title of Claude's with a mark in it that stands for something in the old one"""
    p = store.find(who)
    old = rename.split_head(store.read_text(p))[1]
    if not shows_secrets() and any(title.count(m) > old.count(m) for m in set(HIDDEN.findall(title))):
        raise NoteError("Nothing was renamed: the title has a mark for what is hidden from you, which would be written over it. "
                        "Leave the title as it is; the user can change it.")


def finish(nid, text, at, new, rev, hides=True):
    """A note's new text under its title written, once nothing is lost by it: the answer, with the body and the whole text"""
    head, body = text[:at], text[at:]
    if body.strip() and not new.strip():
        raise NoteError("That would empty the note, which isn't done from here: the user can move it to the trash.")
    if body.endswith("\n") and not new.endswith("\n"):
        new += "\n"
    if hides:
        guarded(body, new, head)
    if windows_ends(body):
        new = new.replace("\n", "\r\n")
    if head and not body:                       # its heading was all there was
        new = "\n" * (2 - min(2, len(head) - len(head.rstrip("\n")))) + new
    if head + new == text:
        raise NoteError("That leaves the note as it is.")
    back = put_aside(text)
    return dict(written(nid, head + new, rev), back=back, body=new, whole=head + new)


def untitled(text, head):
    """A whole new text without the note's own heading at its start, which the window shows as the title and which stays"""
    own = head.strip()
    first, _, rest = text.lstrip("\n").partition("\n")
    return rest.lstrip("\n") if own and first.strip() == own else text


def written(nid, text, expect):
    import notes        # here: notes.py runs this module
    return dict({k: v for k, v in notes.write(nid, text, expect=expect).items() if k in ("id", "title", "folder")},
                rev=store.digest(text))


def backs():
    return note_chat.made(note_chat.state_dir() / "before")


def put_aside(text):
    """The text before a change, in a file only the user reads: the undo's argv would show in the log of changes, and
    what Claude's answer says of it is masked"""
    name = secrets.token_hex(8)
    with open(os.open(backs() / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="") as f:
        f.write(text)
    for old in sorted(backs().iterdir(), key=lambda p: p.stat().st_mtime_ns, reverse=True)[BACKS:]:
        old.unlink(missing_ok=True)
    return name


def unchange(nid, back, expect):
    if not BACK.fullmatch(back) or not (backs() / back).is_file():
        raise NoteError("The text before that change isn't kept any more.")
    _, text = read(nid)
    if store.digest(text) != expect:
        raise NoteError(f"{nid} has changed since, so it's left as it is (⌘Z in the note takes back its last changes).")
    return written(nid, (backs() / back).read_bytes().decode("utf-8"), expect)


def main(command, rest, out):
    words = [a for a in rest if a != "--json"]
    as_json = "--json" in rest
    if command == "current":
        return out(current(), as_json, lambda r: r["text"] if r["note"] else r["about"])
    if command in ("change", "correct"):
        try:
            asked = json.loads(sys.stdin.read())
        except ValueError:
            asked = None
        if not isinstance(asked, dict) or not all(isinstance(asked.get(k, ""), str) for k in ("note", "rev", "selected", "selection", "text")):
            raise NoteError("change takes {note, rev, and one of edits, selected, text} as JSON on stdin, correct {note, rev, edits}.")
        return out((change if command == "change" else correct)(asked), as_json, lambda r: f"Changed {r['id']}")
    if len(words) != 4 or words[0] != "--expect":
        raise NoteError("Usage: notes unchange --expect MD5 ID BACK (as change --json gives them)")
    return out(unchange(words[2], words[3], words[1]), as_json, lambda r: f"Took back the change in {r['id']}")
