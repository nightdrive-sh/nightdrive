"""To and Cc as Mail splits and shows them (#3593).

A name may hold a comma ("Virtanen, Aino" <aino@example.com>), quotes, or come as an encoded word
(=?utf-8?q?Nieminen=2C_Ville?=), so a list is never split on commas by hand: getaddresses() keeps a quoted name
whole. Its names are then decoded, so a draft shows "Mäkinen, Liisa" rather than =?utf-8?b?…?= (formataddr()
encodes any name that isn't ASCII, which is right in a header but unreadable on Claude's card)."""

import re
from email.header import decode_header, make_header
from email.utils import getaddresses

# A name with one of these goes in quotes, as RFC 5322 wants: a bare comma would split it again
SPECIALS = re.compile(r'[()<>\[\]:;@\\,."]')


def decoded(name):
    """A name with its encoded words (RFC 2047) decoded; a name that doesn't decode stays as it was."""
    if "=?" not in name:
        return name
    try:
        return str(make_header(decode_header(name)))
    except (ValueError, LookupError):
        return name


def entries(text):
    """A list's entries, split on the commas and semicolons outside quotes, <> and comments; empty ones left out."""
    out, cur, quoted, depth, angle, esc = [], "", False, 0, False, False
    for c in text:
        if esc:
            esc = False
        elif c == "\\":
            esc = True
        elif quoted:
            quoted = c != '"'
        elif c == '"':
            quoted = True
        elif c == "(":
            depth += 1
        elif c == ")" and depth:
            depth -= 1
        elif c == "<" and not depth:
            angle = True
        elif c == ">" and not depth:
            angle = False
        elif c in ",;" and not depth and not angle:
            out.append(cur)
            cur = ""
            continue
        cur += c
    out.append(cur)
    return [e.strip() for e in out if e.strip()]


def parse(value):
    """(pairs, unreadable): each recipient as (name, address), and the entries that hold no address.

    getaddresses() is strict since Python 3.13: one entry it can't read (an empty field beside a list ending in ", " as
    completion leaves it, or "a@x.fi; b@x.fi") empties the whole result. So each field is read alone, and a field it
    refuses is read entry by entry: a list split on ; as Outlook writes it, too."""
    texts = [str(v) for v in value] if isinstance(value, (list, tuple)) else [str(value or "")]
    out, bad = [], []
    for text in texts:
        if not text.strip():
            continue
        got = [(n, a) for n, a in getaddresses([text]) if a.strip()]
        if not got:
            got = []
            for entry in entries(text):
                one = [(n, a) for n, a in getaddresses([entry]) if a.strip()]
                if one:
                    got += one
                else:
                    bad.append(entry)
        out += [(decoded(n).strip(), a.strip()) for n, a in got]
    return out, bad


def pairs(value):
    """(name, address) for each recipient, from a header's text or a list of them; entries without an address dropped."""
    return parse(value)[0]


def shown(name, address):
    """One recipient as a person reads it: Name <address>, the name quoted when it must be, never encoded."""
    if not name:
        return address
    if SPECIALS.search(name):
        name = '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return f"{name} <{address}>"


def listed(value):
    """Each recipient as shown(), from a header's text or a list."""
    return [shown(n, a) for n, a in pairs(value)]


def addresses(value):
    """Only the addresses, as SMTP gets them."""
    return [a for _, a in pairs(value)]


def checked(value):
    """The addresses to send to; ValueError naming what isn't an address, so nothing goes to only some of a list."""
    got, bad = parse(value)
    bad += [a for _, a in got if "@" not in a.strip("@") or any(c.isspace() for c in a)]
    if bad:
        raise ValueError("Not an address: " + ", ".join(bad))
    return [a for _, a in got]
