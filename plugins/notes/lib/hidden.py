"""The places of a note Claude gets hidden (config/mcp/mask.py), kept out of what it does to the note (#6069).

A change of Claude's is made to the text as *held*: each hidden place is one character of its own there, which no words
of Claude's can hold. So what is found, how many times, and why a change is refused never tell what is in the place,
and a change can't take part of it. Before it is written, every place must still be there, with the same characters
beside it, and be hidden as it was: "PIN: " made "Locker " would give the code at the next read.

rev() is what a change is checked against, a sum only this computer can make and another one each time: a plain MD5 of
the note, given with all of its text but the code, would let the code be found by trying each one, and one the same for
the same text by writing a note with a guess in it.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import unicodedata
from pathlib import Path

import note_chat
from rename import split_head
from store import NoteError, named_after, title_of

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/mcp"))
import mask  # noqa: E402  (after the path above)

MARKS = re.compile("|".join(re.escape(m) for m in (mask.CODE, mask.PASSWORD, mask.KEY, mask.LINK, mask.ID_CODE, mask.CVV,
                                                   mask.EXPIRY, mask.SECRET, "[hidden]")) + r"|•••• ?\d*")
FIRST, LAST = 0x100000, 0x10FFFD     # plane 16's private use: the held places
OWN = re.compile(f"[{chr(FIRST)}-{chr(LAST)}]")
TITLE = re.compile(r"(#{1,6}\s+)(.+?)(\s*#*\s*)")       # store.title_of's
PIN = re.compile(r"(?<!\w)pin(?!\w)", re.I)
WORD = re.compile(r"\w{3,}")
BESIDE = 4          # characters on each side, on its line, that stay: digits joined to a number could show its end


def shows_secrets():
    """Whether Access gives Claude the notes' codes and passwords as they are (run.environment's choices): Notes' own
    tools have that choice as their area's, notes_open from Notes (its options_from), being of another area"""
    def on(variable, *keys):
        try:
            value = json.loads(os.environ.get(variable) or "{}")
            for k in keys:
                value = value.get(k)
        except (ValueError, AttributeError):
            return False
        return value is True
    return on("NIGHTDRIVE_MCP_OPTIONS", "secrets") or on("NIGHTDRIVE_MCP_OPTIONS_FROM", "notes", "secrets")


def rev(path, text, salt=None):
    """Names this text of this very file to Claude; "" when its key can't be kept, which no change takes."""
    salt = salt or secrets.token_hex(8)
    try:
        # The file too, not its name alone: another note put at the name would tell whether its text is the same
        of = json.dumps([salt, str(path), path.stat().st_ino, text])
        return salt + hmac.new(key(), of.encode(), hashlib.sha256).hexdigest()[:24]       # 40 in all, as the tools take it
    except OSError:
        return ""


def is_rev(given, path, text):
    return len(given) > 16 and hmac.compare_digest(given.encode(), rev(path, text, given[:16]).encode())


def summed(text):
    """A name for a text that Claude gets, though the text may have what is hidden from it in it"""
    try:
        return hmac.new(key(), text.encode(), hashlib.sha256).hexdigest()
    except OSError:
        return ""


def key():
    path = note_chat.made(note_chat.state_dir()) / "rev.key"
    if not path.is_file():
        # Whole at its name in one step, never over one made meanwhile
        tmp = path.with_name(f".{secrets.token_hex(8)}")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(secrets.token_bytes(32))
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    return path.read_bytes()


def shown_at(text, shown):
    """For each character of mask.visible's text, its place in the text it was made from: visible only takes characters
    out or puts one in another's place."""
    if shown == text:
        return range(len(text))
    at, i = [], 0
    for c in shown:
        while i < len(text) and c not in (text[i], mask.plain(text[i]), "\n" if text[i] == "\r" else None):
            i += 1
        at.append(i)
        i += 1
    return at


def spans(text):
    """[(its mark, (start, end), (start, end))]: the hidden places in the text, whose line ends are read as \\n, as
    notes_read gives them. Where in it a place is can be read in two
    ways when what follows it is in it too: the first span is the widest it can be, the second what is in it for sure."""
    lines = text.replace("\r\n", "\n")
    shown = mask.visible(lines)
    words, marks = mask.pieces(lines)
    if not marks:
        return []
    # Where each run of words between the places begins, as early and as late as it can; the first and last are certain
    early, late, last = [0], [len(shown) - len(words[-1])], len(words) - 1
    for i in range(1, last):
        early.append(shown.find(words[i], early[-1] + len(words[i - 1]) + 1))
        late.insert(0, shown.rfind(words[last - i], 0, max(0, late[0] - 1)))
    early, late = [*early, late[-1]], [0, *late]
    where = shown_at(text, shown)
    if min(early + late) < 0 or not shown.startswith(words[0]) or not shown.endswith(words[-1]) or where[-1] >= len(text):
        raise NoteError("Nothing was changed: what is hidden from you in this note can't be told apart from the rest. "
                        "The user can change it.")
    out = []
    for i, m in enumerate(marks):
        wide = early[i] + len(words[i]), late[i + 1]
        sure = late[i] + len(words[i]), early[i + 1]
        # mask sets a plain web address aside too, and gives it back as it was
        if wide[0] < wide[1] and shown[slice(*wide)] != m:
            out.append((m, *((where[a], where[b - 1] + 1) if a < b else (where[wide[0]],) * 2 for a, b in (wide, sure))))
    return out


def name_as_read(name, number=True):
    """A title or a file's name as Claude may read it alone. The number a taken name gets is put aside first, as "PIN
    4821 2" doesn't look like a code; number False leaves it out of a name with something hidden"""
    name = unicodedata.normalize("NFC", name)
    said = mask.mask(name)
    first, given = re.fullmatch(r"(.*?)( \d{1,3})?", name, re.S).groups()
    if said != mask.visible(name) or not given:
        return said
    first = mask.mask(first)
    return first if not number and first != mask.visible(name[:-len(given)]) else first + given


def name_hides(name):
    """Whether a title or a file's name has something hidden from Claude when read alone"""
    return name_as_read(name) != mask.visible(unicodedata.normalize("NFC", name))


def name_tells(name):
    """Whether a file's name (without .md) is one Claude doesn't get. "pin" is PIN here, though not in a text: names that
    differ by case are one (store.names_in), so "Gate pin 4821" would be numbered after a hidden "Gate PIN 4821" and tell
    that a guess is right"""
    return name_hides(name) or name_hides(PIN.sub("PIN", name))


def titled(path, text, masked):
    """(the note's title as Claude may read it, whether the file's name tells what is hidden: by itself, or having what the
    title hides). masked: the text as read_as gives it, since the text may tell that a title is a code"""
    # The number of a file named after a code would tell that another note has the same: one made with a guess, say
    title = name_as_read(title_of(path, masked), number=title_of(path, masked) != path.stem)
    real = mask.visible(unicodedata.normalize("NFC", title_of(path, mask.visible(text))))
    if title == real or name_tells(path.stem):
        return title, name_tells(path.stem)
    name = unicodedata.normalize("NFC", path.stem)
    return title, named_after(path, title_of(path, text)) or any(w in name for w in {*WORD.findall(real)} - {*WORD.findall(title)})


class Hidden:
    """A note's text with its hidden places held; with hides off (Access gives Claude the codes) there are none."""

    def __init__(self, text, hides=True):
        self.text, self.hides, self.places, self.held, at = text, hides, [], "", 0
        for span in spans(text) if hides else []:
            mark, (a, b), _ = span
            if a < at:                   # two that can't be told apart: one place
                a = at
            if a < b:
                self.held += text[at:a] + chr(FIRST + len(self.places))
                self.places.append((mark, a, b, span))
                at = b
        self.held += text[at:]
        if self.places and (OWN.search(text) or len(self.places) > LAST - FIRST):
            raise NoteError("Nothing was changed: this note has characters that can't be told from the places hidden from "
                            "you. The user can change it.")

    def at(self, p):
        """Where the text's place p is in held; None inside a hidden one."""
        less = 0
        for _, a, b, _ in self.places:
            if a < p < b:
                return None
            if b <= p:
                less += b - a - 1
        return p - less

    @staticmethod
    def beside(held, i):
        """The characters beside a place, on its line; another place is one of them."""
        return held[max(0, i - BESIDE):i].rpartition("\n")[2], held[i + 1:i + 1 + BESIDE].partition("\n")[0]

    def written(self, held):
        """The text of held as Claude left it (the title too), once every place is where it was and still hidden."""
        for m in set(MARKS.findall(held)) if self.hides else ():
            if held.count(m) > self.held.count(m):
                raise NoteError(f"Nothing was changed: {m} would be written over what it hides from you. Change the text around "
                                "that place with edits, and leave it as it is.")
        if not self.places:
            return held
        if OWN.findall(held) != OWN.findall(self.held):
            gone = [m for i, (m, *_) in enumerate(self.places) if chr(FIRST + i) not in held]
            raise NoteError(f"Nothing was changed: that takes out {', '.join(dict.fromkeys(gone)) or 'a place'}, a place hidden from "
                            "you. Change the text around it with edits; the user can take it out themselves.")
        text, now, at = "", [], 0
        for m in OWN.finditer(held):
            mark, a, b, span = self.places[ord(m.group(0)) - FIRST]
            text += held[at:m.start()]
            by = len(text) - a           # how far the place has gone from where it was
            now.append((mark, a + by, b + by, (mark, *((s + by, e + by) for s, e in span[1:]))))
            text += self.text[a:b]
            at = m.end()
        text += held[at:]
        after = spans(text)
        for i, (mark, a, b, span) in enumerate(now):
            c = chr(FIRST + i)
            if self.beside(held, held.index(c)) != self.beside(self.held, self.held.index(c)) \
                    or span not in after and not any(m == mark and s <= a and b <= e for m, _, (s, e) in after):
                raise NoteError(f"Nothing was changed: that would touch {mark}, a place hidden from you, or the words that tell "
                                "what it is. Leave the characters right beside it and those words as they are.")
        return text


def findable(text):
    """What of the note's text a search of Claude's may find: the marks out too, as words of theirs ("hidden") would be
    found where the code has them and not elsewhere"""
    return text if shows_secrets() else MARKS.sub("\n", read_as(text))


def read_as(text):
    """A note's text as Claude may read it: whole, as what is a code is often told by the words before it, and its title
    alone too, as the listing gives it"""
    return text if shows_secrets() else with_title(mask.mask(text), name_as_read)


def with_title(text, how):
    """The text with its heading's words put through how, when they alone tell something hidden"""
    lead, head, cr, rest = split_head(text)
    m = TITLE.fullmatch(head)
    if not m or not name_hides(m.group(2)):
        return text
    return f"{lead}{m.group(1)}{how(m.group(2))}{m.group(3)}{chr(13) if cr else ''}\n{rest}"
