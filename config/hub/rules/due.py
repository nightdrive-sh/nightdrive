"""Which reminders the Hub is to tell now (#5733), from the collection's files alone: no clock, no network of its own
(server.py has both). The files are config/signals/remind_hub.py's: waiting, sent and answers, a folder a computer.

A reminder is due GRACE seconds past its time, if its computer hasn't taken its waiting file away meanwhile (it told it,
or it was cancelled) and nothing was sent for that time already. The phone's answer comes before the waiting file it
is about: Done ends it, Later moves it to a new time, which the Hub tells too, as the computer may sleep past that one
as well. The computer's own later change (a new time set there after the press) comes before the answer.

One that waits for the phone at a location (#5736: {on, place, since} in place of at) is due GRACE seconds after its
crossing was first seen here, not after it happened: a phone tells late, and a computer that is on takes it meanwhile.
It comes once: the first crossing's, whatever the phone does after it. Later makes it a time's.
"""
import re

import crossings
import phones

GRACE = 60                # s past its time: a computer that is on has told it and its sync has said so
OLD = 12 * 3600           # s: one the Hub itself was off for longer isn't told any more; the computer tells it once on
FILE = re.compile(r"(waiting|sent|answers)/([A-Za-z0-9_-]{1,64})/([A-Za-z0-9_-]{1,64})\.json")
SKEW = 60                 # s the phone's clock may be behind (remind_answers.SKEW)
SENT_KEPT = 24 * 3600     # s a sent file stays after its reminder has gone, for a computer that is just waking
ANSWER_KEPT = 30 * 24 * 3600    # s for a computer that never comes back


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e11


def by_reminder(files):
    """{(host, id): {"waiting": {...}, "sent": {...}, "answers": {...}}} of {path: the file's JSON}."""
    out = {}
    for path, d in files.items():
        m = FILE.fullmatch(path)
        if m and isinstance(d, dict):
            out.setdefault((m.group(2), m.group(3)), {})[m.group(1)] = d
    return out


def next_time(of):
    """(at, message) of one reminder's files: when it comes next as far as the Hub knows, or None."""
    w, a = of.get("waiting"), of.get("answers")
    if w is not None and not number(w.get("at")):
        w = None
    if a is not None and number(a.get("made")) and (w is None or a["made"] + SKEW >= w["at"]):
        if a.get("action") != "later" or not number(a.get("at")):
            return None
        return int(a["at"]), str(a.get("message") or (of.get("waiting") or {}).get("message") or "Reminder")
    return (int(w["at"]), str(w.get("message") or "Reminder")) if w else None


def told(of, at):
    """Whether a phone got it for that time: a sent file with no phone in it is one the Hub began and couldn't finish."""
    s = of.get("sent") or {}
    return s.get("at") == at and bool(s.get("to"))


def at_location(of, rows, waits):
    """(the crossing's time, message) of a reminder that waits for the phone at a location, None before one or once told."""
    s = of.get("sent") or {}
    c = crossings.first(rows, waits)
    if c is None or s.get("to") and number(s.get("at")) and s["at"] >= int(waits[2]):
        return None
    return int(c["made"]), str(of["waiting"].get("message") or "Reminder")


def plan(files, now, not_before=None, seen=None):
    """([(host, id, at, message)] due now, oldest first; the seconds to the next one, or None). not_before: {(host, id):
    a time}, those that didn't go and are tried again then. seen: {(host, id, at): when a crossing was first seen here},
    kept up here."""
    due, later = [], []
    seen = {} if seen is None else seen
    came = crossings.read(files, passed_on=False)
    was, still = dict(seen), {}
    for key, of in by_reminder(files).items():
        waits, answered = crossings.waited(of.get("waiting")), number((of.get("answers") or {}).get("made"))
        n = at_location(of, came.get(key[0], ()), waits) if waits and not answered else next_time(of)
        if n is None or told(of, n[0]) or now - n[0] > OLD:
            continue
        start = n[0]
        if waits and not answered:
            start = still[(*key, n[0])] = was.get((*key, n[0]), now)
        when = max(start + GRACE, (not_before or {}).get(key, 0))
        if when <= now:
            due.append((*key, *n))
        else:
            later.append(when - now)
    seen.clear()
    seen.update(still)
    return sorted(due, key=lambda d: d[2]), min(later) if later else None


def stale(files, now):
    """The files nobody needs any more, for the Hub to take away: its own sent ones, and a lost computer's answers."""
    out = []
    for (host, rid), of in by_reminder(files).items():
        s, a = of.get("sent"), of.get("answers")
        if s is not None and "waiting" not in of and a is None and not now - (s.get("sent") if number(s.get("sent")) else 0) < SENT_KEPT:
            out.append("sent/%s/%s.json" % (host, rid))
        if a is not None and not now - (a.get("made") if number(a.get("made")) else 0) < ANSWER_KEPT:
            out.append("answers/%s/%s.json" % (host, rid))
    return out


def push_files(files):
    """phones.Pushes' files: {host: {"key", "subs"}}."""
    return {p[5:-5]: d for p, d in files.items() if p.startswith("push/") and p.endswith(".json")
            and phones.HOST.fullmatch(p[5:-5]) and isinstance(d, dict)}
