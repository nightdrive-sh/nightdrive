"""Names written the Mac's way, made the Hub's before they are sent (#4566).

macOS names a screenshot "Näyttökuva ….png" with its dots as characters of their own (Unicode NFD: a + U+0308), and the
file keeps that name when it comes here by Ferry or a copy. Linux takes the two spellings for two files that look the
same, so the Hub takes only NFC (protocol.md › Path) and refuses the other: such a file never left its computer. The
apps write NFC themselves when they save a file; this is for what is there already or was copied in by hand.

Sync.push calls settle() after the fetch, so a name is checked against what just came from the Hub too. The Hub never
had the old name, so to it the file is simply new. Both files stay when the NFC name is taken: this one gets " 2". Then
the app's rule writes the new name where the old one was named (Rule.relink: a task's note, a note's link).
"""
import os
import re
import unicodedata
from urllib.parse import quote


def nfc(text):
    return unicodedata.normalize("NFC", text)


def names(root, paths):
    """{path: its NFC path} for those of paths that aren't NFC, with " 2", " 3" … before the suffix of a taken one."""
    out = {}
    for path in paths:
        if nfc(path) == path:
            continue
        stem, ext = os.path.splitext(nfc(path))
        new, n = stem + ext, 2
        while new in out.values() or os.path.lexists(os.path.join(root, new)):
            new, n = "%s %d%s" % (stem, n, ext), n + 1
        out[path] = new
    return out


def move(root, moves):
    """Renames the files; returns the moves that were made. One that can't be (a read-only folder) keeps its name, and
    the Hub's refusal of it shows in the status."""
    done = {}
    for old, new in moves.items():
        src, dest = os.path.join(root, old), os.path.join(root, new)
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.lexists(dest):
                continue        # made since names() looked: the next sync finds another name
            os.rename(src, dest)
        except OSError:
            continue
        done[old] = new
    for d in sorted({os.path.dirname(p) for p in done}, key=len, reverse=True):
        while d and nfc(d) != d:
            empty_into(os.path.join(root, d), os.path.join(root, nfc(d)))
            d = os.path.dirname(d)
    return done


def empty_into(src, dest):
    """What the collection doesn't sync (a PDF among the notes) follows to the folder's NFC name, so two folders that look
    the same don't stay; a name taken there keeps the old folder."""
    try:
        for name in os.listdir(src):
            if not os.path.lexists(os.path.join(dest, name)):
                os.rename(os.path.join(src, name), os.path.join(dest, name))
        os.rmdir(src)
    except OSError:
        pass


def swapper(pairs):
    """A function that writes the new names in a text for the old ones ({old: new}), as they are or percent-encoded (a
    file:// address). In one pass, the longest first and only from a name's start, so that "ä.png" isn't found inside
    "kuvaä.png", which may have got another number."""
    table = {}
    for old, new in pairs.items():
        table[old] = new
        table[quote(old)] = quote(new)
    found = re.compile(r"(?<![\ẁ-ͯ])(?:%s)" % "|".join(
        re.escape(k) for k in sorted(table, key=len, reverse=True)))
    return lambda text: found.sub(lambda m: table[m.group(0)], text)


def settle(rule, paths):
    """Gives those of paths (the collection's files here) that aren't NFC their NFC names; returns {old: new}."""
    if all(nfc(p) == p for p in paths):
        return {}
    done = move(rule.root(), rule.nfc_names(paths))
    if done:
        rule.relink(done)
    return done
