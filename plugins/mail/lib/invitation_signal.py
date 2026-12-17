"""calendar.invitation on the signal bus for an invitation that arrives (Dashboard #3770; the catalogue entry is
Calendar's, plugins/calendar/signals.json): signal_emit.new calls announce() with the messages it has just sent
mail.new for.

One notmuch search tells which of them have an invitation (a text/calendar or application/ics part); each of those,
at most EACH_MAX, is read by Calendar as Mail's card reads it (invitation.py: `calendar invite`, the stranger's file
as data only), and sent only when it asks something of the user: an invitation (METHOD REQUEST) or an event offered
to add (PUBLISH: a ticket, a booking) whose event is in no calendar yet (new) or is newer than the copy in one
(changed). Not cancellations, answers to yours, or what is there already. Without Calendar, nothing.
"""

import email.utils
import subprocess

import ids
import invitation

EACH_MAX = 5       # invitations read in one run: each is a run of Calendar (~0.3 s), inside the fetch's lock
WANTED = ("new", "changed")
METHODS = ("REQUEST", "PUBLISH")
QUERY = "(and {ids} (or (mimetype text/calendar) (mimetype application/ics)))"


def with_invitation(mids):
    """The ids among mids whose message has an invitation's part"""
    if not mids:
        return []
    out = subprocess.run(["notmuch", "search", "--output=messages", "--exclude=false", "--query=sexp",
                          QUERY.format(ids=ids.messages(mids))], capture_output=True, text=True, check=True).stdout
    found = {line.removeprefix("id:") for line in out.split()}
    return [m for m in mids if m in found]


def data_of(info, mid, clean):
    org = info.get("organizer") or {}
    name, addr = email.utils.parseaddr(org.get("address") or "")
    return {"title": clean(info.get("title") or ""), "from": clean(addr or org.get("address") or ""),
            "name": clean(org.get("name") or name), "start": info.get("start") or "", "state": info["state"],
            "method": info["method"], "uid": clean(info.get("uid") or ""), "mail": mid}


def announce(mids, send, clean):
    """send and clean are signal_emit's (passed in: it imports this file). Returns how many went."""
    if not invitation.CALENDAR.exists():
        return 0
    sent = 0
    for mid in with_invitation(mids)[:EACH_MAX]:
        data = invitation.part(mid)
        info = invitation.ask(data, []) if data else None
        if not info or info.get("error") or info.get("method") not in METHODS or info.get("state") not in WANTED:
            continue
        d = data_of(info, mid, clean)
        sent += bool(send("calendar.invitation", d, key=d["uid"] or None))
    return sent
