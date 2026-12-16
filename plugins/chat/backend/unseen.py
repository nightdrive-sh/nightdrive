"""What the top bar's Chat icon counts (#5280): per conversation, the lines not yet seen, and of them the ones that
would have notified (mention.py's rule: a line naming you in a channel, any line from one person). Those put the bar's
dot on the icon; ordinary channel lines only make the menu's row brighter.

Seen is soju's read marker, which every device moves (the window as you read, a phone, another computer): a line at or
before it is seen. A line of one's own counts as having seen what came before it there, as the Hub's notifier takes it
(a reply from another client that doesn't move the marker). Pure: watch.py feeds it lines and markers as soju tells
them, and unseen_test.py holds it to those cases.
"""

import mention
from reserve import SERVICES

MAX_KEPT = 1000          # lines kept per conversation: past that it is "999+" anyway (history.py's CAP)


class Conversation:
    def __init__(self, target, channel):
        self.target = target        # a channel, or the person's nick as they last wrote it
        self.channel = channel
        self.marker = ""            # soju's read marker (an IRCv3 server-time), "" when none
        self.latest = ""            # the newest line's time, anyone's
        self.asked = False          # one has written here (a quiet service's conversation shows only then)
        self.lines = []             # [(time, msgid, notifies)] of others' lines after the marker, oldest first

    @classmethod
    def restored(cls, row):
        """One from the bar's file, as the watcher left it (watch.py's seed): its counts as lines of no time, so any
        marker moved or one's own line clears them, as it would the lines themselves."""
        c = cls(str(row["target"]), not row["private"])
        c.latest = str(row.get("latest") or "")
        c.asked = True
        unseen_, unread = int(row.get("unseen") or 0), int(row.get("unread") or 0)
        c.lines = [("", "", True)] * unseen_ + [("", "", False)] * max(0, unread - unseen_)
        return c

    def mark(self, stamp):
        """soju's read marker moved (here or on another device): what is at or before it is seen. It only moves on."""
        if stamp and stamp > self.marker:
            self.marker = stamp
            self.lines = [ln for ln in self.lines if ln[0] > stamp]

    def add(self, time, sender, text, nicks, msgid=""):
        """A line (plain text, an action's body) from sender; nicks: one's own names (Chat's and the network's)."""
        if time > self.latest:
            self.latest = time
        own = {n.lower() for n in nicks if n}
        if sender.lower() in own:
            self.asked = True
            self.lines = [ln for ln in self.lines if ln[0] > time]      # answered: what came before is seen
            return
        if not text.strip() or sender.lower() in SERVICES or "." in sender:
            return          # a blank line, Chat's own services, a server's
        if self.marker and time <= self.marker:
            return
        if msgid and any(ln[1] == msgid for ln in self.lines):
            return          # the same line from history and live (a reconnect's fill)
        kind = mention.kind(self.target, sender, text, nicks, lambda _t: self.channel)
        self.lines.append((time, msgid, bool(kind)))
        if len(self.lines) > MAX_KEPT:
            self.lines = self.lines[-MAX_KEPT:]

    def unread(self):
        return len(self.lines)

    def unseen(self):
        return sum(1 for ln in self.lines if ln[2])


def row(key, net_name, c, muted):
    """A conversation as the bar's file has it. A muted one (⋯ › Mute notifications) puts no dot: it notifies nothing."""
    quiet = f"{key}/{c.target}".lower() in muted
    return {"network": key, "network_name": net_name, "target": c.target, "private": not c.channel,
            "unseen": 0 if quiet else c.unseen(), "unread": c.unread(), "latest": c.latest, "muted": quiet}


def order(rows):
    """Channels, then conversations with one person; in each the unseen first, then the unread, then the rest (the
    channels by name, the people newest first, as the window's sidebar)."""
    chans = sorted((r for r in rows if not r["private"]), key=lambda r: r["target"].lstrip("#&").lower())
    people = sorted((r for r in rows if r["private"]), key=lambda r: r["latest"], reverse=True)
    first = lambda r: (not r["unseen"], not r["unread"])       # noqa: E731: sorted is stable, so the order above stays
    return sorted(chans, key=first) + sorted(people, key=first)


def total(rows):
    """The dot's count: the unseen mentions and private lines everywhere."""
    return sum(r["unseen"] for r in rows)
