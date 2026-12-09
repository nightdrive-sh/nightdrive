"""schedule's events (Dashboard #3149, #3278, #3762): what runs a row other than the bus. Split from `schedule` so the
command stays small; it runs these as its subcommands (restore, expire, ask).

- restore: at login, timers armed again, login's rows run, missed times run or asked (Run / Skip). Also the safety net
  when the bus was down: a row still in the rules past its time, or marked to wait for an unlock the last session
  never had, runs or asks now.
- expire: an arrival or a leaving not seen in a week (its timer, events.deadline): the row turns missed and asks, Run
  or Skip (Jari 19.11.: it mustn't go quietly). Until answered, the arrival may still come and run it.
- ask: a missed row's question.

Wake, the unlock and places come over the signal bus now (#3762): each row is a rule (config/signals/rules_rows.py),
whose runner waits for the unlock and claims the row. Each row runs once whoever starts it: due() marks it under the
rules' lock, and `fire` takes it out under that lock before running it, so the login's restore and the bus's login
rule can't run one twice, nor lose one: neither needs the other first, as the rows are in the rules.

Each function takes `s`, the schedule script as a namespace (its state, notify, start_now, screen_locked, what…), looked
up at each use, so a test's patch of schedule.X reaches here too.
"""
import subprocess, sys, time

import events
import timers

LATE_HOURS = 12                     # missed over a logout: run at login under this late, else asked (Jari 19.11.)


def due(s, pick):
    """The rows pick(row) chooses become due and start now, each in its own service. They are marked first, under the
    lock, so a second caller starts none twice; one whose start failed stays due, and the next login starts it."""
    with s.state() as rows:
        ids = [r["id"] for r in rows if pick(r)]
        for r in rows:
            if r["id"] in ids:
                r["state"] = "due"
    for rid in ids:
        s.start_now(rid)
    return ids


def restore(s):
    """At login: a timer that went with the last session is armed again; login's rows run; a time missed meanwhile runs
    if it is under LATE_HOURS late, an older one asks. Wake's rows wait for a wake."""
    now = time.time()

    def runs(r):
        if "on" in r:   # login's; and an arrival or a leaving that came under the last session's lock
            return r["on"] == "login" and events.ready(r, now) or r.get("state") == "unlock"
        return r["at"] <= now and r.get("state") != "missed" and now - r["at"] < LATE_HOURS * 3600

    # An event's row (an arrival, a leaving, a wake) left due came, but its start failed before the logout: it runs
    # now, as one that came under the lock does. Left due, nothing would ever pick it again (#4749). Login's own rows
    # run at every login whatever their state.
    with s.state() as rows:
        for r in rows:
            if r.get("on") not in (None, "login") and r.get("state") == "due":
                r["state"] = "unlock"
    due(s, runs)
    ask = []
    with s.state() as rows:
        for r in rows:
            end = events.deadline(r)
            if end is not None and r.get("state") in (None, "missed"):   # an arrival's or a leaving's week
                if end <= now:
                    r["state"] = "missed"
                    ask.append(r["id"])
                elif r.get("state") is None and not timers.armed(s.UNIT + r["id"]):
                    s.arm(r)
            if "on" in r:
                continue
            if r.get("state") == "due" and now - r["at"] < LATE_HOURS * 3600:
                continue   # started above (or its start is under way): due() re-runs one whose start failed
            # An old one left due, its start failed before a logout, is asked as missed: runs() passes it over as too
            # late, so it would otherwise be neither run, asked nor armed again (#4749)
            if r["at"] <= now:
                r["state"] = "missed"
                ask.append(r["id"])
            elif not timers.armed(s.UNIT + r["id"]):
                r.pop("state", None)
                s.arm(r)
    for rid in ask:
        ask_later(s, rid)


def ask_later(s, rid):
    # Each its own question, in the background: an unanswered one mustn't hold the others, nor the login
    subprocess.Popen([s.SELF, "ask", rid], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ask(s, rid):
    """A missed one's question: Run or Skip. Dismissed, it stays in the list as missed (schedule run / cancel)."""
    with s.state() as rows:
        r = next((r for r in rows if r["id"] == rid and r.get("state") == "missed"), None)
    if not r:
        return
    if "on" in r:   # an arrival or a leaving that hasn't come in a week
        summary = ("You didn't arrive at " if r["on"] == "arrive" else "You didn't leave ") + r["place"] + ": "
        body = "Waiting since " + events.day_clock(r.get("from") or r["added"], time.time())
    else:
        summary = "Missed: "
        body = f"Was due {timers.iso(r['at'])[:16].replace('T', ' at ')}, while the computer was off"
    answer = s.notify(r["id"], summary + s.what(r), body + s.by_claude(r),
                      pinned=True, actions=[("run", "Run"), ("skip", "Skip")])
    if answer == "run":
        due(s, lambda x: x["id"] == r["id"] and x.get("state") == "missed")
    elif answer == "skip":
        with s.state() as rows:
            rows[:] = [x for x in rows if x["id"] != r["id"]]


def expire(s, rid):
    """An arrival's or a leaving's week is over and it still waits: missed, and asked now (in this timer's service:
    a question started apart from it would go when the service ends)."""
    with s.state() as rows:
        r = next((r for r in rows if r["id"] == rid and "state" not in r), None)
        if not r or (events.deadline(r) or float("inf")) > time.time() + 60:   # came, cancelled, or not its week yet
            return
        r["state"] = "missed"
    ask(s, rid)


if __name__ == "__main__":
    sys.exit("Run by the schedule command: nightdrive schedule --help")
