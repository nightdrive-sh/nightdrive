"""The places of a note Claude gets hidden (config/mcp/mask.py), kept out of what it does to the note (#6069).

A change of Claude's is made to the text as *held*: each hidden place is one character of its own there, which no words
of Claude's can hold. So what is found, how many times, and why a change is refused never tell what is in the place,
and a change can't take part of it. Before it is written, every place must still be there, with the same characters
beside it, and be hidden as it was: "PIN: " made "Locker " would give the code at the next read.

rev() is what a change is checked against, a sum only this computer can make: a plain MD5 of the note, given with all
of its text but the code, would let the code be found by trying each one.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
from pathlib import Path

import note_chat
from store import NoteError

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/mcp"))
import mask  # noqa: E402  (after the path above)

MARKS = re.compile(r"\[[^\[\]\n]{0,40}hidden\]|•••• ?\d*")      # mask.py's marks, as Claude sees and may write them
FIRST, LAST = 0x100000, 0x10FFFD     # plane 16's private use: the held places
OWN = re.compile(f"[{chr(FIRST)}-{chr(LAST)}]")
BESIDE = 4          # characters on each side, on its line, that stay: digits joined to a number could show its end


def shows_secrets():
    """Whether Access gives Claude codes and passwords as they are (run.environment's choices)"""
    try:
        return json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}").get("secrets") is True
    except (ValueError, AttributeError):
        return False


def rev(text):
    """Names this text to Claude; "" when its key can't be kept, which no change takes."""
    try:
        return hmac.new(key(), text.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()[:32]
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
    """[(its mark, (start, end), (start, end))]: the hidden places in the text. Where in it a place is can be read in two
    ways when what follows it is in it too: the first span is the widest it can be, the second what is in it for sure."""
    shown = mask.visible(text)
    words, marks = mask.pieces(text)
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
        if wide[0] < wide[1]:
            out.append((m, *((where[a], where[b - 1] + 1) if a < b else (where[wide[0]],) * 2 for a, b in (wide, sure))))
    return out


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


def read_as(text):
    """A note's text as Claude may read it: whole, as what is a code is often told by the words before it."""
    return text if shows_secrets() else mask.mask(text)
