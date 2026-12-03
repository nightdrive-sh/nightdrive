"""Open reminders (#3618, #4268): one that came stays open until Done, so a dismissed or lost banner doesn't lose it.

Every banner goes through tell(): remind's fire, restore and expire, and a rule's remind action (actions.py, also a
hold's text). It records the reminder open first, then rings the banner (quickshell/RemindToast.qml) or, without
Quickshell, a pinned notification. The same id told again replaces its row, so a weekly rule doesn't pile up.

  reminders-open.json  {reminders: [{id, message, note, came, closed, returns}]} under timers' lock
                       closed: when its banner was closed without Done (null until then); returns: what is left of
                       its comebacks (1h, login: #4270 rings them)
  reminders-done.json  the last KEEP_DONE done, whole, for `remind reopen` (the undo of Done)

`remind` runs the commands here (tell, done, reopen, later, closed, open), as it runs remind_events.py's: each cmd_
takes `s`, the remind script as a namespace (its state, arm…), looked up at each use, so a test's patch reaches here.
"""
import datetime, json, os, re, subprocess, sys, time

import timers

OPEN = None                 # the files; None: under ~/.local/state, resolved at each use (the tests' HOME counts)
DONE = None
KEEP_DONE = 20
RETURNS = ["1h", "login"]   # a closed, undone one comes back once in an hour, then at the next login (#4270)
LATER = {"15": 15 * 60, "60": 60 * 60}
TOMORROW_AT = (9, 0)        # Later › tomorrow: 9:00 by the local clock
APP, ICON = "Remind", "lucide:alarm-clock"
ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def state_path(name):
    return os.path.expanduser("~/.local/state/nightdrive/" + name)


def rows():
    return timers.locked_rows(OPEN or state_path("reminders-open.json"), "reminders",
                              valid=lambda r: isinstance(r.get("message"), str))


def done_rows():
    return timers.locked_rows(DONE or state_path("reminders-done.json"), "reminders",
                              valid=lambda r: isinstance(r.get("message"), str))


def record(rid, message, note, now=None):
    """rid open from now, in place of the same id's row (a rule's earlier firing, an earlier Later)."""
    r = {"id": rid, "message": message, "note": note or "", "came": round(time.time() if now is None else now),
         "closed": None, "returns": list(RETURNS)}
    with rows() as open_:
        open_[:] = [x for x in open_ if x["id"] != rid] + [r]
    return r


def banner(rid, message, note, tries=1):
    """The reminder as Quickshell's banner (quickshell/RemindToast.qml); False when it isn't there to show it. At login
    Quickshell may still be starting: restore gives it a few tries."""
    for i in range(tries):
        try:
            p = subprocess.run(["qs", "ipc", "call", "remind", "ring", rid, message, note],
                               capture_output=True, text=True, timeout=10)
            if p.stdout.strip() == "ok":
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
        if i + 1 < tries:
            time.sleep(2)
    return False


def notify(summary, body=""):
    # Without the banner: pinned (Notifs.qml's x-nightdrive-pin), so it stays until dismissed and gets through Do Not
    # Disturb, as an alarm would
    subprocess.run(["notify-send", "-a", APP, "-i", ICON, "-h", "boolean:x-nightdrive-pin:true",
                    "-h", "string:x-dunst-stack-tag:remind", "--", summary, body], capture_output=True)


def tell(rid, message, note, tries=1, fallback=None):
    """Recorded open, then rung: the one path of every reminder's banner. fallback(message, note) in place of notify
    (the rule runner's, which the tests' buses silence)."""
    record(rid, message, note)
    if not banner(rid, message, note, tries):
        (fallback or notify)(message, note)


def take(rid):
    """The open row out of the file → the row, or None when it isn't open."""
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == rid), None)
        if r is not None:
            open_.remove(r)
    return r


def later_at(choice, now):
    """Later's time: in 15 or 60 minutes, or tomorrow at 9:00. None for another choice."""
    if choice in LATER:
        return int(now) + LATER[choice]
    if choice == "tomorrow":
        day = datetime.date.fromtimestamp(now) + datetime.timedelta(days=1)
        return int(datetime.datetime.combine(day, datetime.time(*TOMORROW_AT)).timestamp())
    return None


def public(r):
    """An open one as `remind open` and `remind list` give it: list's fields (when and state "open", the time ones
    null), with its note, when it came and when its banner was closed."""
    return {"id": r["id"], "when": "open", "label": "open", "at": None, "at_unix": None, "clock": None,
            "minutes_left": None, "place": None, "from": None, "state": "open", "message": r["message"],
            "note": r.get("note", ""), "came": timers.iso(r["came"]), "came_unix": int(r["came"]),
            "closed": timers.iso(r["closed"]) if r.get("closed") else None}


def said(r):
    return f"open since {timers.clock(r['came'])}  {r['message']}  ({r['id']})"


def listed():
    """The open ones, oldest first, for remind list."""
    with rows() as open_:
        return sorted(open_, key=lambda r: r["came"])


def out(a, data, text):
    print(json.dumps(data, ensure_ascii=False) if getattr(a, "json", False) else text)


def checked(rid):
    if not ID.match(rid or ""):
        die("An id is letters, digits, - and _ (remind open)", 2)
    return rid


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def cmd_tell(s, a):
    s.tell(checked(a.id), a.message.strip() or s.DEFAULT_MESSAGE, a.note or "")


def cmd_done(s, a):
    r = take(a.id)
    if r is None:
        die(f"No open reminder {a.id}: done already, or never came (remind open)")
    with done_rows() as kept:
        kept[:] = [k for k in kept if k["id"] != r["id"]] + [{**r, "done": round(time.time())}]
        del kept[:-KEEP_DONE]
    out(a, {"done": public(r)}, f"Done: {r['message']}")


def cmd_reopen(s, a):
    """A done one open again, as it was: the undo of Done (Claude's remind_done)."""
    with done_rows() as kept:
        r = next((k for k in kept if k["id"] == a.id), None)
        if r is None:
            die(f"No done reminder {a.id}: open again already, or done long ago")
        kept.remove(r)
    r = {k: v for k, v in r.items() if k != "done"}
    with rows() as open_:
        open_[:] = [x for x in open_ if x["id"] != r["id"]] + [r]
    out(a, public(r), f"Open again: {r['message']}")


def cmd_closed(s, a):
    """Its banner closed without Done (a swipe, ✕, Esc): still open, marked closed. Its returns are #4270's."""
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == a.id), None)
        if r is None:
            die(f"No open reminder {a.id} (remind open)")
        r["closed"] = round(time.time())
    out(a, public(r), f"Closed, still open: {r['message']}")


def cmd_later(s, a):
    """Off the open list, back as a waiting time reminder with the same id and message: its timer armed again."""
    now = time.time()
    at = later_at(a.choice, now)
    if at is None:
        die("Later: 15, 60 or tomorrow", 2)
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == a.id), None)
    if r is None:
        die(f"No open reminder {a.id}: done already, or never came (remind open)")
    row = {"id": r["id"], "at": at, "message": r["message"]}
    with s.state() as waiting:
        old = next((x for x in waiting if x["id"] == row["id"]), None)
        if old is not None:   # a Later already waiting for it: this one takes its place
            s.disarm(old["id"])
            waiting.remove(old)
        ok, err = s.arm(row)
        if not ok:
            die("The timer didn't start: " + (err or "systemd-run failed"))
        waiting.append(row)
    take(r["id"])   # only once it waits again: a timer that didn't start leaves it open
    out(a, s.public(row), f"Later: at {timers.clock(at)}  {row['message']}  ({row['id']})")


def cmd_open(s, a):
    open_ = listed()
    out(a, {"reminders": [public(r) for r in open_]}, "\n".join(said(r) for r in open_) or "No open reminders")


if __name__ == "__main__":
    sys.exit("Run by the remind command: nightdrive remind --help")
