"""A reminder's Done and Later from the phone, come through the Hub (#5733): pressed while this computer was off or out
of the phone's reach, so they couldn't come as Companion's request (config/companion/lib/remindapi.py). The Hub client
runs `remind answers` after a sync that has some (config/hub/lib/remind_rule.py); config/signals/remind_hub.py has the
files, config/companion/protocol.md what a phone writes in one.

An answer is to the reminder as it had come by the time of the press (made):
- open here since: done, or waiting again, as the banner's own Done and Later;
- waiting here, its time passed (the computer slept past it) or its event come (it waits for the unlock, or the Hub
  told the phone of a location's while this computer was off, #5736): done without
  ever showing, or waiting for the new time, marked put_off so that who waits for the unlock leaves it to its timer
  (rules_rows.put_off);
- anything else (done or put off here since, cancelled, the same rule's next one): answered already, nothing to do.
A Later whose time has passed too comes at once, as any late one. Each answer's file goes once it is done: taken away
last, so a crash does it again, which then finds nothing.

Run by the remind command as remind_open.py's: `s` is that script as a namespace.
"""
import subprocess, time

import remind_hub
import remind_open

SKEW = 60                 # s the phone's clock may be behind this one's: less than the shortest wait it could mistake
SOON = 2                  # s: the timer of a Later that has passed already (one set in the past never comes)


def came(r):
    """When an open one came: for one told late or after the unlock, when the phone had it."""
    return r.get("due") or r["came"]


def came_at(row):
    """When a waiting one came as the phone sees it: its time, or for an event (wake, login, a place) when it began to
    wait for the unlock (rules_rows.take); None before that. A location's the Hub told: from when it counted, as a Later's
    time takes the arrival's place in what the Hub says it told."""
    if remind_hub.is_time(row):
        return row["at"]
    if remind_hub.is_placed(row) and remind_hub.told_at(row):
        return remind_hub.since(row)
    return row.get("waited") if row.get("state") == "unlock" else None


def set_again(s, rows, row):
    """row (its new time) among the waiting ones in place of the same id's, its timer armed → whether it was."""
    old = next((x for x in rows if x["id"] == row["id"]), None)
    if old is not None:
        s.disarm(old["id"])
        rows.remove(old)
    ok, _ = s.arm({**row, "at": max(row["at"], int(time.time()) + SOON)})
    if ok:
        rows.append(row)
    elif old is not None:
        rows.append(old)
    return ok


def keep_done(row):
    with remind_open.done_rows() as kept:
        kept[:] = [k for k in kept if k["id"] != row["id"]] + [{**row, "done": round(time.time())}]
        del kept[:-remind_open.KEEP_DONE]


def answer_open(s, rid, a):
    """→ whether it was open here for this answer."""
    r = next((x for x in remind_open.listed() if x["id"] == rid), None)
    if r is None or came(r) > a["made"] + SKEW:
        return False
    if a["action"] == "later":
        with s.state() as rows:
            if not set_again(s, rows, {"id": rid, "at": int(a["at"]), "message": r["message"], "put_off": True,
                                       **remind_open.kept(r)}):
                return True         # no timer: it stays open, as the banner's Later leaves it
        remind_open.take(rid)
    else:
        remind_open.unreturn(s, rid)
        r = remind_open.take(rid)
        if r is not None:
            keep_done(r)
    dismiss(rid)
    return True


def answer_waiting(s, rid, a, skew=SKEW):
    """→ the row the answer was to, as it is now (a Later's with its new time), None when there is none, or False when
    Later's timer didn't start. skew: 0 for one pressed straight to this computer, whose own clock says when."""
    with s.state() as rows:
        r = next((x for x in rows if x["id"] == rid and came_at(x) and came_at(x) <= a["made"] + skew), None)
        if r is None:
            return None
        if a["action"] == "later":
            row = {"id": rid, "at": int(a["at"]), "message": r["message"], "put_off": True, **remind_open.kept(r)}
            return row if set_again(s, rows, row) else False
        s.disarm(rid)
        rows.remove(r)
    # As one that came and was done here, so that `remind reopen` undoes it
    done = {"id": rid, "message": r["message"], "note": "", "came": int(came_at(r)), "closed": None, "returns": [],
            "back": None, **remind_open.kept(r)}
    keep_done(done)
    return done


def dismiss(rid):
    """Its banner off the screen, if it is up (RemindToast.qml), as when the phone answers through Companion."""
    try:
        subprocess.run(["qs", "ipc", "call", "remind", "dismiss", rid], capture_output=True, timeout=5,
                       stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def cmd_answers(s, a):
    for rid, ans in remind_hub.answers():
        if ans is not None and not answer_open(s, rid, ans):
            answer_waiting(s, rid, ans)
        remind_hub.drop("answers", rid)
