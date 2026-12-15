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

import ircclient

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
    for form in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"):     # another server may give whole seconds
        try:
            t = datetime.strptime(stamp, form).replace(tzinfo=timezone.utc)
            break
        except ValueError:
            pass
    else:
        return ""
    t += timedelta(milliseconds=1)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def page(net, target, before=None):
    """One page of a conversation's lines, oldest first; whether older ones may be left (the page came full); and the
    page's own oldest time (edge), where the next page starts: lines Chat doesn't show (CTCP, a service's) count too,
    so a page of only those doesn't end the history. Only the lines shown (net.line): a service's greetings before
    one's own first line to it are left out (the quiet line they made in a channel is for when they come)."""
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
    edge = next((m.tags["time"] for m in got if m.tags.get("time")), "")
    # A page that reaches no further back (a full page in the oldest one's millisecond) can't go on
    more = len(got) >= size and bool(edge) and (not before or edge < before)
    return lines, more, edge


def opening(net, target, marker, got=None):
    """The latest page, and the pages back to the read marker when it is older than them (at most CAP lines)."""
    lines, more, edge = got or page(net, target)
    while more and marker and len(lines) < CAP and edge > marker:
        older, more, edge = page(net, target, edge)
        ids = {ln["id"] for ln in lines if ln["id"]}
        lines = [ln for ln in older if not ln["id"] or ln["id"] not in ids] + lines
    return lines, more, edge


def older(net, target, before):
    """The page before a time the window has: told as `older`, which it puts before its lines. One that fails is told
    too (error), so the window stops saying it is loading and may ask again."""
    try:
        lines, more, edge = page(net, target, before)
    except ircclient.IRCError as e:
        net.emit("older", target=target, lines=[], more=True, edge=before, before=before, error=str(e))
        return
    net.emit("older", target=target, lines=lines, more=more, edge=edge, before=before)
