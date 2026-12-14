"""What notifies (#5164): a line naming the user in a channel, or any line from one person. Used by chatd on the
desktop and by the Hub's notifier, so both say yes to the same lines; app/Nick.js names() is the window's own copy
of the rule (its unread badge), and mention_test.py holds the two to the same cases.
"""

import re

from reserve import SERVICES

TEXT_MAX = 300           # characters of a line in a notification: the relay carries ~2800 bytes encrypted


def names(text, nick):
    """Whether text names nick. Not \\b: a nickname may end in - or hold [ ], which aren't word characters."""
    if not nick:
        return False
    return re.search(r"(^|[^\w\[\]\-])" + re.escape(nick) + r"(?![\w\[\]\-])", text, re.I) is not None


def kind(target, sender, text, nicks, ischannel):
    """'mention', 'message' (one person's) or '' for a line (target, sender, text: plain, an action's body) that the
    user's nicknames nicks (theirs everywhere, and the one this network gives) didn't send."""
    low = {n.lower() for n in nicks if n}
    if not sender or sender.lower() in low or sender.lower() in SERVICES or "." in sender:
        return ""           # one's own (from another device too), the services', a server's
    if not ischannel(target):
        return "message"
    return "mention" if any(names(text, n) for n in nicks if n) else ""


def body(text):
    """A line as the notification shows it: plain text, one line, cut. Strangers' words: nothing in it is markup."""
    text = " ".join(text.split())
    return text if len(text) <= TEXT_MAX else text[:TEXT_MAX - 1] + "…"
