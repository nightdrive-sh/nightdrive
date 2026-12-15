"""A conversation's history from soju, a page at a time (#5234).

On opening, the latest PAGE lines; where the user's read marker is older than those, pages back to it (at most CAP
lines), so the New line and everything since are there. Scrolling to the top asks for the page before the oldest line
shown (`older`), until soju has no more. soju keeps every line (`message-store db`, no expiry), so "no more" is where
it began to keep them.

A page asks for the lines before the oldest one's time plus a millisecond: lines of one burst can share a millisecond,
and BEFORE that time exactly would skip those not yet shown. The few already there come again, and go by their msgid
(here while paging back, in the window for `older`).
"""

from datetime import datetime, timedelta, timezone

PAGE = 100       # lines a page asks for; soju may cap it lower (its CHATHISTORY in ISUPPORT)
CAP = 1000       # lines loaded back to the read marker on opening; past them the window's scrolling loads more


def page_size(sess):
    try:
        most = int(sess.isupport.get("CHATHISTORY") or 0)
    except ValueError:
        most = 0
    return min(PAGE, most) if most > 0 else PAGE


def later(stamp):
    """The time a millisecond after an IRCv3 server-time ("2026-12-15T12:00:00.123Z"); "" for one that isn't."""
    try:
        t = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return ""
    t += timedelta(milliseconds=1)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def page(net, target, before=None):
    """One page of a conversation's lines, oldest first, and whether older ones may be left (the page came full).
    Only the lines shown (net.line): a service's greetings before one's own first line to it are left out (the quiet
    line they made in a channel is for when they come, not history's)."""
    size = page_size(net.sess)
    when = "*"
    if before:
        when = "timestamp=" + (later(before) or before)
    got = net.sess._batch(f"CHATHISTORY {'BEFORE' if before else 'LATEST'} {target} {when} {size}", "chathistory")
    lines = []
    for m in got:
        if m.command in ("PRIVMSG", "NOTICE"):
            ln = net.line(m, net.sess)
            if ln and ln["kind"] != "note":
                lines.append(ln)
    return lines, len(got) >= size


def oldest(lines):
    return next((ln["time"] for ln in lines if ln["time"]), "")


def opening(net, target, marker, lines=None, more=None):
    """The latest page, and the pages back to the read marker when it is older than them (at most CAP lines)."""
    if lines is None:
        lines, more = page(net, target)
    while more and marker and len(lines) < CAP and oldest(lines) and oldest(lines) > marker:
        got, more = page(net, target, oldest(lines))
        ids = {ln["id"] for ln in lines if ln["id"]}
        new = [ln for ln in got if not ln["id"] or ln["id"] not in ids]
        if not new:
            break           # a full page of lines already here: nothing older comes this way
        lines = new + lines
    return lines, bool(more)


def older(net, target, before):
    """The page before a time the window has: told as `older`, which it puts before its lines."""
    lines, more = page(net, target, before)
    net.emit("older", target=target, lines=lines, more=more, before=before)
