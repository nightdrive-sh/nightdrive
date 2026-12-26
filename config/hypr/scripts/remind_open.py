"""Open reminders (#3618, #4268): one that came stays open until Done, so a dismissed or lost banner doesn't lose it.

Every banner goes through tell(): remind's fire, restore and expire, and a rule's remind action (actions.py, also a
hold's text). It records the reminder open first, then rings the banner (quickshell/RemindToast.qml) or, without
Quickshell, a pinned notification. The same id told again replaces its row, so a weekly rule doesn't pile up.

  reminders-open.json  {reminders: [{id, message, note, came, closed, returns, signal}]} under timers' lock
                       closed: when its banner was closed without Done (null until then); returns: what is left of
                       its comebacks; back: the one on its way (a unix time, "login", or null); signal: a rule's
                       (id rule-…), what its text was filled from (actions.cause_of: {} none, null unknown), so
                       Claude sees the text only when it may see that signal (signals/claude_view.py, #4822). A Later
                       or a comeback keeps it in its time row
  Its comebacks (#4270): closed and not done, it comes back once in an hour (a time row in the rules with its id and
  again: true, so the bus brings it, after the unlock as any), closed again at the next login (restore rings it), and
  after that only the list has it. A comeback rings the same open row: its came, note and what is left stay.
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
RULE_MADE = "rule-"         # a rule's reminder's id (actions.remind)


def state_path(name):
    return os.path.expanduser("~/.local/state/nightdrive/" + name)


def rows():
    return timers.locked_rows(OPEN or state_path("reminders-open.json"), "reminders",
                              valid=lambda r: isinstance(r.get("message"), str))


def done_rows():
    return timers.locked_rows(DONE or state_path("reminders-done.json"), "reminders",
                              valid=lambda r: isinstance(r.get("message"), str))


def record(rid, message, note, now=None, again=False, signal=None, row=None):
    """rid open from now, in place of the same id's row (a rule's earlier firing, an earlier Later). again: its comeback
    (#4270), the same row rung again with what is left of its returns → None when it no longer waits for that hour
    (done, or the same rule's next firing in its place, whose returns start afresh): nothing to ring. row: a Remind
    row's as it was claimed; the time the phone had it, before it came here, is kept as due, as it may have been
    answered there since (remind_answers.py)."""
    with rows() as open_:
        old = next((x for x in open_ if x["id"] == rid), None)
        if again:
            if old is None or old.get("back") in (None, "login"):
                return None
            old.update(closed=None, back=None)
            return old
        r = {"id": rid, "message": message, "note": note or "", "came": round(time.time() if now is None else now),
             "closed": None, "returns": list(RETURNS), "back": None}
        if rid.startswith(RULE_MADE):
            r["signal"] = signal
        if row and (row.get("late") or row.get("state") == "unlock"):
            import remind_answers
            r["due"] = remind_answers.came_at(row) or r["came"]
        open_[:] = [x for x in open_ if x["id"] != rid] + [r]
    return r


def banner(rid, message, note, tries=1):
    """The reminder as Quickshell's banner (quickshell/RemindToast.qml); False when it isn't there to show it. At login
    Quickshell may still be starting: restore gives it a few tries. One that answers but has no banner yet is making it
    (#6051): asked again for a moment, or the banner would come beside the notification that stood in for it."""
    for i in range(tries):
        try:
            for _ in range(10):
                p = subprocess.run(["qs", "ipc", "call", "remind", "ring", rid, message, note],
                                   capture_output=True, text=True, timeout=10)
                if p.stdout.strip() == "ok":
                    return True
                if "Target not found" not in p.stdout:
                    break
                time.sleep(0.1)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if i + 1 < tries:
            time.sleep(2)
    return False


def notify(summary, body="", r=None):
    # Without the banner: pinned (Notifs.qml's x-nightdrive-pin), so it stays until dismissed and gets through Do Not
    # Disturb, as an alarm would. A rule's is marked as actions.notify_argv marks its own (#4822): the bus's, so it
    # never comes back as notification.received, whose signal would give Claude its text (remind.came has it, judged
    # by claude_view), and with the signal it was filled from, for notifications_recent
    rule = bool(r) and str(r.get("id", "")).startswith(RULE_MADE)
    cause = ["-h", "string:x-nightdrive-src:signals"] if rule else []
    if rule and r.get("signal") != {}:
        cause += ["-h", "string:x-nightdrive-cause:" + json.dumps(r.get("signal"), ensure_ascii=False)]
    subprocess.run(["notify-send", "-a", APP, "-i", ICON, "-h", "boolean:x-nightdrive-pin:true",
                    "-h", "string:x-dunst-stack-tag:remind", *cause, "--", summary, body], capture_output=True)


def tell(rid, message, note, tries=1, fallback=None, again=False, signal=None, row=None):
    """Recorded open, then rung: the one path of every reminder's banner. fallback(message, note) in place of notify
    (the rule runner's, which the tests' buses silence). again: a comeback, rung with the open row's own note. signal:
    a rule's, what its text came from (record). row: a Remind row's as it was claimed: whether the phone knows (came)."""
    r = record(rid, message, note, again=again, signal=signal, row=row)
    if r is not None:
        came(r["id"], r["message"], r["note"], row)
        ring(r, tries, fallback)


def came(rid, message, note="", row=None):
    """remind.came on the signal bus (#4361): Companion takes it to the phone while nobody is at the computer. Also
    as one starts to wait for the unlock (rules_rows.take), as nothing rings behind the lock. Through the `signals`
    command (NIGHTDRIVE_SIGNALS: the tests' own), which never waits; with no bus, nothing. row's told_by: the phone has it
    already, from the Hub or as it began to wait for the unlock (remind_hub.told), so Companion doesn't push it again."""
    cmd = os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.join(os.path.dirname(os.path.realpath(__file__)), "signals")
    data = {"id": rid, "text": message[:300], "note": (note or "")[:300]}
    if row:
        try:
            import remind_hub       # config/signals: on the path of whatever claims rows
            data.update(remind_hub.told(row))
        except Exception as e:      # noqa: BLE001: whatever is wrong with the Hub's files, the banner still comes
            print(f"remind: the Hub's word on {rid}: {e!r}", file=sys.stderr, flush=True)
    data = json.dumps(data)         # as \u…: half a letter from a synced file can't be an argument as it is
    try:
        subprocess.run([cmd, "emit", "remind.came", "--json", data, "--src", "remind", "-q"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def ring(r, tries=1, fallback=None):
    if not banner(r["id"], r["message"], r["note"], tries):
        if fallback:
            fallback(r["message"], r["note"])
        else:
            notify(r["message"], r["note"], r)


def kept(r):
    """What a time row made of an open one (Later, a comeback) keeps of it besides its id and message: a rule's signal."""
    return {"signal": r["signal"]} if "signal" in r else {}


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
            "closed": timers.iso(r["closed"]) if r.get("closed") else None, "back": back(r)}


def back(r):
    """When it comes back: ISO 8601, "login", or None (not closed, or its comebacks used up)."""
    b = r.get("back")
    return b if b in (None, "login") else timers.iso(b)


def said(r):
    b = r.get("back")
    when = "" if b is None else "  back at login" if b == "login" else f"  back at {timers.clock(b)}"
    return f"open since {timers.clock(r['came'])}{when}  {r['message']}  ({r['id']})"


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


def unreturn(s, rid):
    """Its comeback's time row (again: true) out of the rules, its timer stopped: done or waiting by Later instead."""
    with s.state() as waiting:
        old = [x for x in waiting if x["id"] == rid and x.get("again")]
        for x in old:
            s.disarm(x["id"])
            waiting.remove(x)


def not_open_yet(s, rid, action, at=None):
    """The phone's Done or Later to one it was told of that isn't open here yet: it waits for the unlock, or its
    time passed while the computer slept or was off: just woken it asks the Hub first, and started again it is told only
    at the first unlock (#5734). → its row; dies when there is none."""
    import remind_answers
    answer = {"action": action, "at": at, "made": time.time()}
    r = remind_answers.answer_waiting(s, rid, answer, skew=0)
    if r is None and s.remind_hub.on():
        with s.state() as waiting:
            placed = any(x["id"] == rid and s.remind_hub.is_placed(x) for x in waiting)
        if placed:          # only the Hub knows whether it told a location's, and this computer may have just woken
            s.remind_hub.ask()
            r = remind_answers.answer_waiting(s, rid, answer, skew=0)
    if r is False:
        die("The timer didn't start")
    if r is None:
        die(f"No open reminder {rid}: done already, or never came (remind open)")
    return r


def cmd_done(s, a):
    r = take(a.id)
    if r is None:
        r = not_open_yet(s, a.id, "done")
        out(a, {"done": s.shown(a, [(public(r), r)])[0]}, f"Done: {r['message']}")
        return
    unreturn(s, r["id"])
    with done_rows() as kept:
        kept[:] = [k for k in kept if k["id"] != r["id"]] + [{**r, "done": round(time.time())}]
        del kept[:-KEEP_DONE]
    out(a, {"done": s.shown(a, [(public(r), r)])[0]}, f"Done: {r['message']}")


def cmd_reopen(s, a):
    """A done one open again, as it was: the undo of Done (Claude's remind_done)."""
    with done_rows() as kept:
        r = next((k for k in kept if k["id"] == a.id), None)
        if r is None:
            die(f"No done reminder {a.id}: open again already, or done long ago")
        kept.remove(r)
    r = {k: v for k, v in r.items() if k != "done"}
    if r.get("back") not in (None, "login"):   # its hour's timer went with Done: the login is still to come
        r["back"] = "login" if "login" in r.get("returns", []) else None
        r["returns"] = [x for x in r.get("returns", []) if x != "login"]
    with rows() as open_:
        open_[:] = [x for x in open_ if x["id"] != r["id"]] + [r]
    out(a, s.shown(a, [(public(r), r)])[0], f"Open again: {r['message']}")


def cmd_closed(s, a):
    """Its banner closed without Done (a swipe, ✕, Esc): still open, marked closed, and its next comeback on its way
    (#4270): in an hour as a time row, then at login, then none. A banner closed twice doesn't spend two."""
    now = round(time.time())
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == a.id), None)
    if r is None:
        die(f"No open reminder {a.id} (remind open)")
    returns, b = list(r.get("returns", [])), r.get("back")
    if b is None and returns:
        nxt = returns.pop(0)
        b = "login"
        if nxt == "1h":
            b = now + 3600
            if not arm_return(s, r, b):   # no timer: it waits for the login instead, its last
                b = "login"
                returns = [x for x in returns if x != "login"]
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == a.id), None)
        if r is None:   # done meanwhile
            unreturn(s, a.id)
            die(f"No open reminder {a.id} (remind open)")
        r.update(closed=now, returns=returns, back=b)
    when = "" if b is None else ", back at the next login" if b == "login" else f", back at {timers.clock(b)}"
    out(a, public(r), f"Closed, still open{when}: {r['message']}")


def arm_return(s, r, at):
    """Its comeback as a time row in the rules, the same id and message, again: true: the bus brings it after the
    unlock as any reminder (a Later's row in its place is replaced, as Later replaces one)."""
    row = {"id": r["id"], "at": at, "message": r["message"], "again": True, **kept(r)}
    with s.state() as waiting:
        old = next((x for x in waiting if x["id"] == row["id"]), None)
        if old is not None:
            s.disarm(old["id"])
            waiting.remove(old)
        ok, _ = s.arm(row)
        if ok:
            waiting.append(row)
    return ok


def login(s):
    """At login (restore): the ones whose comeback is the login rung once, after which only the list has them."""
    with rows() as open_:
        due = [x for x in open_ if x.get("back") == "login"]
        for x in due:
            x.update(back=None, closed=None)
    for x in due:   # after the lock: a banner that hangs doesn't keep it
        ring(x, tries=10)


def cmd_later(s, a):
    """Off the open list, back as a waiting time reminder with the same id and message: its timer armed again."""
    now = time.time()
    at = later_at(a.choice, now)
    if at is None:
        die("Later: 15, 60 or tomorrow", 2)
    with rows() as open_:
        r = next((x for x in open_ if x["id"] == a.id), None)
    if r is None:
        row = not_open_yet(s, a.id, "later", at)
        out(a, s.public(row), f"Later: at {timers.clock(at)}  {row['message']}  ({row['id']})")
        return
    # put_off: a comeback of it that waits for the unlock leaves this to its own timer (rules_rows.put_off)
    row = {"id": r["id"], "at": at, "message": r["message"], "put_off": True, **kept(r)}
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
