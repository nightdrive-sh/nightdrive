"""remind's events (Dashboard #3279, #3762): what tells a reminder other than the bus. Split from `remind` so the
command stays small, as schedule_events.py is from `schedule`; it runs these as its subcommands (restore, expire).

- restore: at login, timers armed again, missed times told, login's reminders told, an arrival's or a leaving's week
  timer armed again (or, past it, told as not seen). Also the safety net when the bus was down: whatever is still in
  the rules past its time, or marked to wait for an unlock the last session never had, is told now.
  The open ones closed twice come back once more now (remind_open.login, #4270).
- expire: an arrival or a leaving not seen in a week (its timer, events.deadline): the reminder comes anyway, with the
  note "Didn't arrive at work" (Jari 19.11.: it mustn't go quietly). Told, it is gone, as any reminder that came.

Wake, the unlock and places come over the signal bus now (#3762): each reminder is a rule (config/signals/
rules_rows.py), and the rule's runner waits for the unlock. Each reminder is told once whoever comes first: it is
taken out of the rules under their lock before it is told, so the login's restore and the bus's login rule can't tell
one twice, and neither needs the other first.

Each function takes `s`, the remind script as a namespace (its state, arm, armed, disarm, take_row,
remind_open…), looked up at each use, so a test's patch of remind.X reaches here too.
"""
import sys, time

import events
import timers


def take(s, pick):
    """The rows pick(row) chooses, out of the rules (under their lock), so no other caller tells them again."""
    with s.state() as rows:
        out = [r for r in rows if pick(r)]
        rows[:] = [r for r in rows if r not in out]
    for r in out:
        if events.deadline(r) is not None:
            s.disarm(r["id"])   # its week's timer: it came
    return out


def note(r, now):
    """The banner's second line: why it comes now. On arriving at work; a missed time's; a week not seen."""
    if "on" not in r:
        return "Missed while you were away: due at " + timers.clock(r["at"])
    if r.get("expired"):
        # short: the banner's second line has room for little more
        return ("Didn't arrive at " if r["on"] == "arrive" else "Didn't leave ") + r["place"] + " in a week"
    return events.describe(r, now)


def open_all(s, rows):
    """Every one of them open (remind_open.record) and told to the phone, before any banner: the first banner may wait
    for Quickshell, and one that is neither in the rules nor open meanwhile can't be answered, so the phone's Done or
    Later was lost (#5753). → the open rows to ring; a comeback that no longer waits for its hour has none."""
    now = time.time()
    opened = []
    for r in rows:
        o = s.remind_open.record(r["id"], r["message"], note(r, now), again=bool(r.get("again")),
                                 signal=r.get("signal"), row=r)
        if o is not None:
            opened.append((o, r))
    for o, r in opened:
        s.remind_open.came(o["id"], o["message"], o["note"], r)
    return [o for o, _ in opened]


def unanswered(s, o):
    """Whether o is still open as it was recorded: not done, put off or closed since, nor told again by another."""
    return any(x["id"] == o["id"] and x["came"] == o["came"] and not x.get("closed") for x in s.remind_open.listed())


def ring_all(s, opened, tries=1):
    """Their banners one by one, none for one answered while it waited its turn or for Quickshell: asked before each
    try, so the tries are here and not remind_open.banner's."""
    for o in opened:
        for left in reversed(range(tries)):
            if not unanswered(s, o):
                break
            if not left:
                s.remind_open.ring(o)   # the last try: a notification when there is no banner
            elif s.remind_open.banner(o["id"], o["message"], o["note"]):
                break
            else:
                time.sleep(2)


def restore(s):
    """At login: missed times and login's reminders told, an arrival that came under the last session's lock too; the
    timers that went with the last session armed again. Wake's reminders wait for a wake. The missed times ask the Hub
    first: the phone may have them, done or put off already (remind_hub.settle, #5733)."""
    s.remind_hub.settle()
    now = time.time()
    there = set()

    def due(r):
        if "on" not in r:
            return r["at"] <= now
        if r["id"] in there:
            return True             # the phone has it from the Hub: it came, whatever this computer saw
        end = events.deadline(r)
        if end is not None and end <= now and r.get("state") is None:
            r["expired"] = True   # told with its note: the week went by while away
            return True
        return r.get("state") == "unlock" or r["on"] == "login" and events.ready(r, now)

    with s.state() as rows:
        there.update(s.remind_hub.told_there(rows))
    opened = open_all(s, take(s, due))   # at once: until then the phone's answer finds nothing
    with s.state() as rows:
        for r in rows:
            if s.timed(r) and r.get("state") is None and not s.armed(r["id"]):
                s.arm(r)
    ring_all(s, opened, tries=10)   # Quickshell may still be starting
    s.remind_open.login(s)   # a closed one's comeback at login (#4270): rung once, then only the list


def expire(s, rid):
    """An arrival's or a leaving's week is over and it still waits: told now, with why (note). Under the lock it waits
    for the unlock (marked, and expired, so a login's restore tells it the same way if the session ends first); an
    arrival meanwhile tells it as such instead, and this nothing."""
    with s.state() as rows:
        r = next((r for r in rows if r["id"] == rid and r.get("state") is None
                  and (events.deadline(r) or float("inf")) <= time.time() + 60), None)
    if r is None:   # came, cancelled, or not its week yet
        return
    r = s.take_row(rid, expired=True)
    if r is not None:
        r["expired"] = True
        ring_all(s, open_all(s, [r]))


if __name__ == "__main__":
    sys.exit("Run by the remind command: nightdrive remind --help")
