"""Your notes in a search made outside Mail's window (#5671): mail_search and `nightmail search` (browse.py), and Mail's
own Claude (chat_read.py). app/notes.js does it in the window, and the rules are its: each plain word or "phrase" of the
query that a note has becomes (word or id:"…"), and fields, operators and parentheses stay notmuch's.

One thing differs: here a word is a whole word, unless it ends with a star, and a star after a word with a digit isn't
one. The window looks from a word's start because it searches as you type; here that would let Claude find a code that a
note's text hides from it (mask.py) piece by piece.

What this gives is still only a query: the caller leaves out the mail Access › Mail blocks around it, noted or not."""

import re
import unicodedata

import mailnotes

MOST = 300        # ids a word may bring, as in notes.js
ROOM = 50_000     # characters all of a query's ids may take: it is one argument of notmuch's, at most 128 KB
SPLIT = re.compile(r"[\s!-/:-@\[-`{-~«»“”„‘’…–—·•¿¡]+")
FIELD = re.compile(r"[+-]?[A-Za-z_]+:")
NEAR = re.compile(r"(?:^|[\s()])(?:near|adj)(?:/\d+)?(?:$|[\s()])", re.I)      # these take only words beside them
PAIRS = {'"': '"', "{": "}", "/": "/"}


def words(text):
    """A text's words in lower case with a space around each: " paid 22 12 " """
    found = [w for w in SPLIT.split(unicodedata.normalize("NFC", text).lower()) if w]
    return f" {' '.join(found)} " if found else ""


def term(word, notes, room):
    """The word, or it and the messages whose notes have it, the newest notes first, as many as room characters hold."""
    find = words(word)
    if not find:
        return word
    if word.endswith("*") and not re.search(r"\d", word):
        find = find[:-1]
    ids = list(dict.fromkeys(n["message"] for n in reversed(notes) if find in words(n["text"])))[:MOST]
    terms = []
    for one in map(quoted, ids):
        room -= len(one.encode()) + len(" or ")
        if room < 0:
            break
        terms.append(one)
    return f"({word} or {' or '.join(terms)})" if terms else word


def quoted(mid):
    """A message's id as a term of a query: a stranger's may hold anything, a quote too."""
    return 'id:"' + mid.replace('"', '""') + '"'


def value_end(text, i):
    """Where a field's value from i on ends: "…", {…}, /…/, (…), or up to a space or parenthesis."""
    if text[i:i + 1] in PAIRS:
        end = text.find(PAIRS[text[i]], i + 1)
        return len(text) if end < 0 else end + 1
    if text[i:i + 1] == "(":
        depth = 0
        for j in range(i, len(text)):
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            if depth == 0:
                return j + 1
        return len(text)
    return i + len(re.match(r"[^\s()]*", text[i:]).group())


def query(text, notes=None):
    notes = mailnotes.every() if notes is None else notes
    if not notes or NEAR.search(text):
        return text
    out, i, room = "", 0, ROOM
    while i < len(text):
        if text[i] in "()" or text[i].isspace():
            out, i = out + text[i], i + 1
            continue
        if text[i] == '"':
            end = text.find('"', i + 1)
            if end < 0:
                return out + text[i:]
            word = text[i:end + 1]
            found = term(word, notes, room)
            out, i, room = out + found, end + 1, room - len(found.encode()) + len(word.encode())
            continue
        field = FIELD.match(text, i)
        if field:
            end = value_end(text, field.end())
            out, i = out + text[i:end], end
            continue
        word = re.match(r'[^\s()"]+', text[i:]).group()
        plain = not re.fullmatch(r"and|or|not|xor", word, re.I) and word[0] not in "+-"
        found = term(word, notes, room) if plain else word
        out, i, room = out + found, i + len(word), room - len(found.encode()) + len(word.encode())
    return out
