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
title stays: a new one is notes_rename's, which names the file too. Claude reads the text with its codes hidden, and no
change of its reaches those places (hidden.py), unless the user gives it Notes' codes in Access.
"""

import json
import os
import re
import secrets
import sys

import note_chat
import rename
import store
from hidden import OWN, Hidden, is_rev, mask, name_hides, rev, shows_secrets, summed, titled
from store import NoteError

BACKS = 100           # as many as the log of changes keeps (config/mcp/changes.py): the texts before the last changes, kept for their undo
AROUND = 80           # characters on each side that tell where the cursor is
BACK = re.compile(r"[0-9a-f]{16}")


def read(nid):
    """(its file, its whole text): one that isn't UTF-8 can't be written back as it was, so it isn't changed"""
    p = store.path_of(nid)
    try:
        return p, p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise NoteError(f"{store.shown_id(nid)} isn't UTF-8 text, so it can't be read or changed here.")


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
    return summed(json.dumps([state["note"], *state["selection"][:3]]))[:12]


def hidden_body(text):
    """The text under the title as Claude may see it. Masked whole, as the title may be what tells a code ("Bank PIN")"""
    if shows_secrets():
        return text[under_title(text):]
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
    title = store.title_of(p, text) if shows_secrets() else titled(p, text, mask.mask(text))[0]
    out = {"note": nid, "title": title, "rev": rev(p, text), "text": body, "selection": None}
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


def edited(body, edits, place):
    """The body, its hidden places held (hidden.py), with each edit's old text, found exactly once, replaced by its new"""
    if not isinstance(edits, list) or not edits:
        raise NoteError("edits is a list of {old, new}.")
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict) or not isinstance(e.get("old"), str) or not isinstance(e.get("new"), str) or not e["old"]:
            raise NoteError(f"Edit {i} needs old (text that is in the note) and new.")
        found = 0 if place.places and OWN.search(e["old"]) else body.count(e["old"])
        if found != 1:
            raise NoteError(f"Nothing was changed: edit {i}'s old is in the note {found} times, and it must be there once, "
                            "word for word" + (". Give more of the text around it." if found else ", not a hidden place in it."))
        body = body.replace(e["old"], own_words(e["new"], place))
    return body


def own_words(text, place):
    if place.places and OWN.search(text):
        raise NoteError("Nothing was changed: the new text has characters that stand for what is hidden from you here.")
    return text


def change(asked):
    ways = [w for w in ("edits", "selected", "text") if w in asked]
    if len(ways) != 1:
        raise NoteError("Give one of edits, selected and text.")
    state, said = note_chat.showing(), asked.get("note", "")
    nid = store.meant(said)
    if nid not in state.get("recent", []):
        raise NoteError(f"{said} hasn't been open in the window in this conversation, so it isn't changed here: the user opens "
                        "it and asks. notes_append can add to its end.")
    if state.get("conflict") and nid == state.get("note"):
        raise NoteError("The user hasn't settled two versions of this note (Keep mine, Keep theirs): ask them to first.")
    p, text = read(nid)
    if not is_rev(asked.get("rev", ""), p, text):
        raise NoteError(f"{said} has changed since you read it, so nothing was changed: notes_open gives it as it is now.")
    at = under_title(text)
    plain = (lambda s: s.replace("\r\n", "\n")) if windows_ends(text[at:]) else (lambda s: s)
    head, body, place = held(plain(text[:at]), plain(text[at:]), not shows_secrets())
    if ways == ["edits"]:
        new = edited(body, asked["edits"], place)
    elif ways == ["selected"]:
        span = selected(state, text) if nid == state.get("note") else None
        if not span or span[0] < at:
            raise NoteError("Nothing was changed: there is no selection in this note now. Ask the user which part they mean.")
        if not asked.get("selection") or asked["selection"] != selection_id(state):
            raise NoteError("Nothing was changed: the user has something else selected now than what you read (selection is "
                            "its id). notes_open gives it; for the earlier place, use edits.")
        start, end = (place.at(len(plain(text[:p]))) for p in span)
        if start is None or end is None:
            raise NoteError("Nothing was changed: the selection cuts a place hidden from you. The user can change it.")
        whole = head + body
        new = whole[len(head):start] + own_words(asked["selected"], place) + whole[end:]
    else:
        new = untitled(own_words(asked["text"], place), head)
    done = finish(nid, text, head, body, new, place)
    if ways == ["selected"]:
        note_chat.select(state["selection"], span[0], len(done["whole"]) - len(text) + span[1], done["whole"])
    return {k: v for k, v in done.items() if k != "whole"}


def correct(asked):
    """Places of a note that needn't be open (#6069), by the rev its reader got: one write, the title left as it is. The
    hidden places are guarded only while Claude gets them hidden (Access's choice for codes)"""
    if "edits" not in asked:
        raise NoteError("correct takes {note, rev, edits}.")
    nid = store.note_id(store.find(asked.get("note", "")))
    p, text = read(nid)
    if not is_rev(asked.get("rev", ""), p, text):
        raise NoteError(f"{store.shown_id(nid)} has changed since you read it, so nothing was changed: notes_read gives it as it is now.")
    at = under_title(text)
    head, body = text[:at], text[at:]
    if windows_ends(body):
        head, body = head.replace("\r\n", "\n"), body.replace("\r\n", "\n")
    head, body, place = held(head, body, not shows_secrets())
    done = finish(nid, text, head, body, edited(body, asked["edits"], place), place)
    return {k: v for k, v in done.items() if k != "whole"}


def title_kept(who, title):
    """Refuses a new title of Claude's that takes out a hidden place, or the word that told one in the text ("Bank PIN"); also
    one that only the title or the file's name read alone tells, as the file is named after the title"""
    kept(who, lambda text, place: rename.titled(text, own_words(" ".join(title.split()), place))[0])
    p = store.find(who)
    if not shows_secrets() and (name_hides(p.stem) or name_hides(store.title_of(p))):
        raise NoteError("Nothing was changed: this note's name has a place hidden from you, which a new title would take out. "
                        "The user can rename it.")


def end_kept(who, text):
    """The same of text added at the note's end"""
    kept(who, lambda was, place: was + ("" if not was or was.endswith("\n") else "\n") + own_words(text, place))


def kept(who, done):
    place = Hidden(store.find(who).read_bytes().decode("utf-8", "replace"), not shows_secrets())
    place.written(done(place.held, place))


def held(head, body, hides=True):
    """The title and the text under it with the hidden places held, and what tells them (Hidden)"""
    place = Hidden(head + body, hides)
    at = place.at(len(head))
    if at is None:
        raise NoteError("Nothing was changed: a place hidden from you goes over the note's title. The user can change it.")
    return place.held[:at], place.held[at:], place


def windows_ends(body):
    """Whether all its lines end in \\r\\n: Claude writes \\n, and such a note keeps its own"""
    return "\r\n" in body and "\n" not in body.replace("\r\n", "")


def finish(nid, text, head, body, new, place):
    """A note's new text (held, as head and body are) under its title written, once nothing is lost by it: the answer, with
    the whole text. text: the file's, which windows_ends() may tell to be otherwise than body"""
    if body.strip() and not new.strip():
        raise NoteError("That would empty the note, which isn't done from here: the user can move it to the trash.")
    if body.endswith("\n") and not new.endswith("\n"):
        new += "\n"
    if head and not body:                       # its heading was all there was
        new = "\n" * (2 - min(2, len(head) - len(head.rstrip("\n")))) + new
    whole = place.written(head + new)
    at = under_title(text)
    if windows_ends(text[at:]):                 # as the note has them, the title's own as they were
        whole = text[:at] + whole[len(text[:at].replace("\r\n", "\n")):].replace("\n", "\r\n")
    if whole == text:
        raise NoteError("That leaves the note as it is.")
    back = put_aside(text)
    return dict(written(nid, whole, text), back=back, whole=whole)


def untitled(text, head):
    """A whole new text without the note's own heading at its start, which the window shows as the title and which stays"""
    own = head.strip()
    first, _, rest = text.lstrip("\n").partition("\n")
    return rest.lstrip("\n") if own and first.strip() == own else text


def written(nid, text, was):
    import notes        # here: notes.py runs this module
    return dict({k: v for k, v in notes.write(nid, text, expect=store.digest(was)).items() if k in ("id", "title", "folder", "md5")},
                rev=rev(store.path_of(nid), text))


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
    p, text = read(nid)
    if store.digest(text) != expect:
        raise NoteError(f"{store.shown_id(store.note_id(p))} has changed since, so it's left as it is (⌘Z in the note takes back its last changes).")
    return written(store.note_id(p), (backs() / back).read_bytes().decode("utf-8"), text)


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
