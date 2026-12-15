"""A person's short description (#5220): IRC's realname (gecos), what /whois shows under a name.

One's own is a line the user writes once for every network (hubconf's settings.json, so every computer has the same),
sent as the realname: soju keeps it per network and passes it on with SETNAME where the network has it (else soju
connects to that network again to give it). Empty is the nick, as Chat sent before.

Others' come from WHO (asked once per channel or person a connection, when the window shows them), extended-join and
SETNAME, and are shown only when they say something: a realname that is just the nick or the ident (most clients'
default), or a client's placeholder, is hidden.
"""

import re

MAX = 50                # Libera's REALLEN; longer is cut by most networks anyway
# Clients' defaults that tell nothing (HexChat's "realname", a bot framework's "Unknown")
PLACEHOLDERS = {"realname", "real name", "unknown", "user", "username", "nobody", "none", "name", "irc", "anonymous"}
_FORMAT = re.compile(r"\x03(\d{1,2}(,\d{1,2})?)?|[\x02\x0f\x11\x16\x1d\x1e\x1f]")   # mIRC colours and styles


def _key(text):
    """Letters and digits only, lower case: "Aurora_", "~aurora" and "aurora" are one."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def shown(nick, user, real):
    """What the window shows of someone's realname, or "" when it says nothing beyond their name."""
    real = " ".join(_FORMAT.sub("", real or "").split())
    key = _key(real)
    if not key or real.lower() in PLACEHOLDERS:
        return ""
    if key in (_key(nick), _key(user or "")):
        return ""
    return real


def clean(text):
    """One's own as typed: one line, its spaces collapsed, at most MAX characters."""
    return " ".join(_FORMAT.sub("", str(text or "")).split())[:MAX].strip()


def who_reply(params):
    """A WHO reply's line (352: me channel user host server nick flags :hops realname) → (nick, user, realname)."""
    if len(params) < 8:
        return None
    hops_real = params[-1].split(" ", 1)
    return params[5], params[2], hops_real[1] if len(hops_real) > 1 else ""
