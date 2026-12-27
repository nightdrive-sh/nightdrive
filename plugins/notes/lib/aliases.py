"""The id Claude gets for a note whose name tells what is hidden from it (#6076): "Gate PIN 4821.md" is listed as
"Gate PIN [code hidden]", so its path can't be its id. "hidden-dpjmckhoabln.md" is, in the note's own folder, and every
command takes it (store.path_of). Which notes get one is told by store.shown_id, from hidden.py; the file's name stays.

The id is made up and kept here, by the note's path. One worked out from the path could be tried against: Claude moves the
note away, writes one with a guess as its title where it was, and the same id again would say the guess is right. So a
new file at a path never has the id of the one before it (follow), and a note keeps its own when renamed or moved here, and in the trash,
where it doesn't matter what has its place meanwhile.
"""

import contextlib
import fcntl
import json
import os
import re
import secrets

import note_chat
import store

ALIAS = re.compile(r"(?:.*/)?(hidden-[a-p]{12})(?:\.md)?")
LETTERS = str.maketrans("0123456789abcdef", "abcdefghijklmnop")     # no digits: mask.py would take the id for a password
TRASH = ".trash/"     # before its name there, a note in the trash: no note's id, as nothing hidden is a note
KEPT = 2000           # past this many, those whose file is gone are let go (one in the trash may come back until then)


def path():
    return note_chat.state_dir() / "aliases.json"


def read():
    """{alias: the note's id}"""
    try:
        kept = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


@contextlib.contextmanager
def changed():
    """The aliases to change, written back whole; one at a time, as two lists may both meet a new note"""
    note_chat.made(path().parent)
    with open(path().with_suffix(".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = read()
        was = dict(kept)
        yield kept
        if kept == was:
            return
        if len(kept) > KEPT:
            kept = {a: n for a, n in kept.items() if (store.ROOT / n).is_file()}
        tmp = path().with_suffix(".tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(kept, f, ensure_ascii=False)
        os.replace(tmp, path())


def has(nid):
    return nid in read().values()


def of(nid):
    """The id Claude gets for this note, made at first; "" when it can't be kept, which names no note"""
    alias = next((a for a, n in read().items() if n == nid), None)
    try:
        if alias is None:
            with changed() as kept:
                alias = next((a for a, n in kept.items() if n == nid), None) or f"hidden-{secrets.token_hex(6).translate(LETTERS)}"
                kept[alias] = nid
    except OSError:
        return ""
    return f"{nid.rpartition('/')[0]}/{alias}{store.SUFFIX}".lstrip("/")


def real(said):
    """The note's own id an alias stands for, whatever folder is written before it; None for anything else, one in the trash too"""
    m = ALIAS.fullmatch(said.strip())
    nid = read().get(m.group(1)) if m else None
    return None if nid is None or nid.startswith(TRASH) else nid


def follow(old, new):
    """The note at old is at new now; with no old, new is a note just made. Either way what was at new before isn't"""
    if old == new or not path().is_file():
        return
    try:
        with changed() as kept:
            for alias in [a for a, n in kept.items() if n == new]:
                del kept[alias]
            for alias in [a for a, n in kept.items() if n == old]:
                kept[alias] = new
    except OSError:
        pass            # the change is made: the note gets another id, or none


def card(rest):
    """`notes card -- NOTE`: what the confirmation card says of a note Claude names by its alias, which tells the user
    nothing: its own name. Nothing for any other, also one that isn't there: Claude would hear so without the card."""
    said = rest[-1] if rest else ""
    try:
        nid = store.note_id(store.find(said))
        # An alias goes on when the name no longer tells a code, or Access gives codes
        rows = {"The note": nid} if real(said) or store.shown_id(nid) != nid else {}
    except (store.NoteError, OSError):
        rows = {}
    print(json.dumps(rows, ensure_ascii=False))
