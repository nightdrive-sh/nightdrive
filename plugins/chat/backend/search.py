#!/usr/bin/env python3
"""A channel's or a conversation's messages searched (#5534): soju's own search (soju.im/search), over everything it
keeps, not only the lines the window has loaded. No index of Chat's own: soju has one (its database's full-text
search), so a word matches as a word, not a part of one.

For chatd (run on a network's thread through net.do):
- found(net, target, text): the messages with the text, newest first (at most LIMIT), told as `found`.
- around(net, target, time, until): a hit older than the window's lines, with everything between: the page before it
  and the lines from it up to until (the oldest time the window has), told as `around`; the window puts them before
  its lines as an older page, so the history stays whole and the latest lines keep coming under it. Further back than
  REACH lines from the window's oldest is told as an error instead of a history with a hole in it.

From a terminal (`chat search`): search.py [--json] [--network NAME] TARGET WORDS…, on the soju Chat uses (the Hub's,
else this computer's while it runs).
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import history  # noqa: E402
import hubconf  # noqa: E402
import ircclient  # noqa: E402
from network import plain  # noqa: E402
from reserve import SERVICES  # noqa: E402
from soju_service import Soju  # noqa: E402

LIMIT = 100         # hits asked for: soju gives the newest that many
REACH = 20000       # lines loaded between a hit and the window's oldest at most
HOME = os.path.expanduser("~/.local/share/nightdrive/chat")


def shown(net, got):
    """The lines Chat shows (net.line: no CTCP, no services' words) of a batch, oldest first."""
    out = []
    for m in got:
        if m.command in ("PRIVMSG", "NOTICE"):
            ln = net.line(m, net.sess)
            if ln and ln["kind"] != "note":
                out.append(ln)
    return out


def hits(net, target, text, limit=LIMIT):
    """The messages with the text in one channel or conversation, newest first."""
    ircclient.check_target(target)
    got = net.sess._batch("SEARCH " + ircclient.format_tags({"in": target, "text": text, "limit": limit}),
                          "soju.im/search")
    return list(reversed(shown(net, got)))


# Run on a network's thread: every failure is told to the window, which would otherwise wait for an answer; a lost
# connection is raised on after it, for the thread to connect again
def found(net, target, text):
    try:
        lines = hits(net, target, text) if text.strip() else []
    except (ircclient.IRCError, ValueError, OSError) as e:
        net.emit("found", target=target, text=text, lines=[], error=str(e) or type(e).__name__)
        if isinstance(e, OSError):
            raise
        return
    net.emit("found", target=target, text=text, lines=lines)


def earlier(stamp):
    """The time a millisecond before an IRCv3 server-time; the stamp itself for one that isn't."""
    from datetime import datetime, timedelta, timezone
    for form in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            t = datetime.strptime(stamp, form).replace(tzinfo=timezone.utc) - timedelta(milliseconds=1)
            return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"
        except ValueError:
            pass
    return stamp


def between(net, target, start, until, most=None):
    """The lines after start up to until's millisecond, oldest first, a page at a time; None past `most` of them.
    BETWEEN leaves both ends out, and lines of one burst can share a millisecond: each page starts a millisecond before
    the last one's newest and ends a millisecond past until, so none of a shared millisecond is skipped; those already
    taken go by their msgid (and the window's own by theirs)."""
    size = history.page_size(net.sess)
    most = REACH if most is None else most
    until = history.later(until) or until
    out, ids, last = [], set(), ""
    while start < until:
        got = net.sess._batch(f"CHATHISTORY BETWEEN {target} timestamp={start} timestamp={until} {size}", "chathistory")
        for ln in shown(net, got):
            if not ln["id"] or ln["id"] not in ids:
                ids.add(ln["id"])
                out.append(ln)
        if len(out) > most:
            return None
        stamps = [m.tags["time"] for m in got if m.tags.get("time")]
        # A page that reaches no further than the last (a full page in one millisecond) can't go on
        if len(got) < size or not stamps or stamps[-1] <= last:
            break
        last = stamps[-1]
        start = earlier(last)
    return out


def around(net, target, time_, until):
    try:
        ircclient.check_target(target)
        lines, more, edge = history.page(net, target, time_)       # the hit and the page before it
        after = between(net, target, earlier(time_), until) if until else []
    except (ircclient.IRCError, ValueError, OSError) as e:
        net.emit("around", target=target, time=time_, lines=[], error=str(e) or type(e).__name__)
        if isinstance(e, OSError):
            raise
        return
    if after is None:
        net.emit("around", target=target, time=time_, lines=[], error="too far back to show it with the rest")
        return
    ids = {ln["id"] for ln in lines if ln["id"]}
    lines += [ln for ln in after if not ln["id"] or ln["id"] not in ids]
    net.emit("around", target=target, time=time_, lines=lines, more=more, edge=edge)


# ---- from a terminal --------------------------------------------------------------------------------------------------

class Off(Exception):
    pass


def soju(home):
    """(addr, user, password) of the soju Chat uses, as watch.py finds it; Off while this computer's isn't running."""
    hub = hubconf.hub()
    if hub:
        return hubconf.addr(hub), hub["user"], hub["password"]
    s = Soju(home)
    if not s.answering():
        raise Off("Chat's soju isn't running: open Chat first")
    try:
        with open(s.account) as f:
            user, password = f.read().split("\n")[:2]
    except (OSError, ValueError):
        raise Off("Chat has no account in its soju yet: open Chat first") from None
    return s.addr, user, password


class _Net:
    """What hits() wants of a network for one search from a terminal: its session and the window's rule for a line
    (network.Network.line): no CTCP, no server notices, and never Chat's own words with NickServ and soju, whose
    REGISTER carries the password soju keeps in its history."""

    def __init__(self, sess):
        self.sess = sess

    def line(self, m, sess):
        text, kind = plain(m.params[-1]), "msg"
        if text.startswith("\x01"):
            body = text.strip("\x01")
            if not body.startswith("ACTION "):
                return None
            text, kind = body[7:], "action"
        to = m.params[0] if m.params else ""
        channel = to[:1] in (sess.isupport.get("CHANTYPES") or "#&")
        if m.command == "NOTICE" and not m.nick or "." in m.nick and not channel:
            return None
        if m.nick.lower() in SERVICES or to.lower() in SERVICES:
            return None
        where = to if channel or m.nick == sess.nick else m.nick
        return {"target": where, "from": m.nick, "text": text, "time": m.tags.get("time", ""),
                "id": m.tags.get("msgid", ""), "kind": kind}


def pick(nets, name):
    """The network meant, by its id or name; none named: every network, each asked in turn."""
    if name:
        low = name.lower()
        return [n for n in nets if low in (str(n["id"]).lower(), str(n.get("name", "")).lower())]
    return nets


def main(argv=None):
    ap = argparse.ArgumentParser(prog="chat search", description="Search a channel's or a conversation's messages, "
                                 "all soju keeps, newest first.")
    ap.add_argument("--json", action="store_true", help="the hits as JSON: [{from, text, time, id, target}]")
    ap.add_argument("--network", help="the network's name (Libera) when more than one has that channel or person")
    ap.add_argument("--home", default=os.environ.get("CHAT_HOME") or HOME)
    ap.add_argument("--addr", default=os.environ.get("CHAT_ADDR"), help="another soju (tests): unix:PATH")
    ap.add_argument("--user", default=os.environ.get("CHAT_USER"))
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("target", help="#channel, or a person's nickname")
    ap.add_argument("words", nargs="+")
    a = ap.parse_args(argv)
    text = " ".join(a.words)
    try:
        conn = (a.addr, a.user, os.environ.get("CHAT_PASSWORD", "")) if a.addr else soju(a.home)
        b = ircclient.Bouncer(*conn)
        try:
            nets = pick(b.networks(), a.network)
        finally:
            b.close()
        if not nets:
            print(f"no network {a.network}" if a.network else "no networks in Chat yet", file=sys.stderr)
            return 2
        out, failed = [], []
        for n in nets:
            s = ircclient.Session(*conn, n["id"])
            try:
                got = hits(_Net(s), a.target, text, a.limit)
            except ircclient.IRCError as e:
                got = []            # a target that network hasn't: the others may; said if none answers
                failed.append(f"{n.get('name', n['id'])}: {e}")
            finally:
                s.close()
            for h in got:
                h["network"] = n.get("name", n["id"])
            out += got
    except (Off, ircclient.IRCError, OSError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 1
    if failed and len(failed) == len(nets):
        print("Couldn't search: " + "; ".join(failed), file=sys.stderr)
        return 1
    out.sort(key=lambda h: h["time"], reverse=True)
    out = out[:a.limit]
    if a.json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
    elif not out:
        print(f"Nothing with “{text}” in {a.target}", file=sys.stderr)
        return 1
    else:
        for h in out:
            where = f" ({h['network']})" if len(nets) > 1 else ""
            print(f"{h['time'][:16].replace('T', ' ')}{where}  {h['from']}: {h['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
