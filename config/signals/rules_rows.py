"""Schedule's commands and Remind's reminders as rules (Dashboard #3762): each row is one rule in rules.json, so the
bus fires them (timer.fired, wake, login, place.*) and `rules list` shows them, while `schedule` and `remind` keep their
own logic over the same rows (missed ones, Run / Skip, a week's limit, --from, uncancel).

A row's rule: {"id": "remind-<row id>", "app": "remind", "row": {the row as the command keeps it}, "on", "if", "do",
"once": true, "by", "label", "created"}. on, if and do follow from the row (as_rule):
  a time       on timer.fired, if rule eq <its id>: the row's systemd timer sends it (timer_fire.py)
  wake, login  on wake, on login
  arrive PLACE on place.arrive, if place eq PLACE (leave: place.leave)
  --from       if @ts ge FROM: an event before then doesn't count
               for a place, else @ts ge the row's making: a phone's arrival may come hours late (place_report.py), and
               "when I come home", said at home, means the next time
  do           remind: the Remind banner; schedule: `schedule fire ID`, so its notifications and journal stay its own

Once and only once (the user relies on these every day): whatever starts a row (the bus's runner, a timer whose bus
didn't answer, a login's restore, `schedule run`, a missed one's Run) takes it out of the file under the lock first
(claim) and only the one that got it acts. Under the screen lock it is marked state "unlock" and waits; cancelled
meanwhile, nothing happens; a session that ends first leaves it marked, and the next login's restore runs it.

The old state files (reminders.json, schedule.json) are moved in at the first touch (locked() does it, under both
locks), then renamed *.migrated in the same lock, so a machine that updates keeps every row and its armed timers keep working.
"""
import contextlib, copy, os, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.realpath(os.path.join(HERE, "../hypr/scripts"))
sys.path.insert(0, HERE)
sys.path.insert(1, SCRIPTS)

import rules_store  # noqa: E402
import timers  # noqa: E402  hypr/scripts: the old files' lock, systemd timers

APPS = ("remind", "schedule")
LEGACY_KEY = {"remind": "reminders", "schedule": "commands"}
TIMER_FIRE = os.path.join(HERE, "timer_fire.py")
LABEL = 100               # of the row's text in the rule's label (rules_store.LABEL_MAX is 120)
PLACED = ("arrive", "leave")


def rule_id(app, rid):
    return f"{app}-{rid}"


def unit(app, rid):
    """The row's timer unit, as remind and schedule have always named it: an armed one survives the update."""
    return f"nightdrive-{app}-{rid}"


def timer_argv(app, rid):
    """What a time row's timer runs: timer.fired to the bus, or the rule itself when no bus takes it."""
    return [TIMER_FIRE, app, rid]


def as_rule(app, row, created=None):
    """The rule a row is: its trigger from when it waits, its action from what it does (module docstring)."""
    rid = rule_id(app, row["id"])
    on, cond = row.get("on"), []
    if on is None:
        trigger = "timer.fired"
        cond.append({"field": "rule", "op": "eq", "value": rid})
    elif on in PLACED:
        trigger = "place." + on
        cond.append({"field": "place", "op": "eq", "value": row.get("place", "")})
    else:
        trigger = on
    start = row.get("from") or (row.get("added") if on in PLACED else None)
    if start:
        cond.append({"field": "@ts", "op": "ge", "value": start})
    if app == "remind":
        text = row.get("message") or "Reminder"
        do = [{"type": "remind", "text": text, "note": note(row)}]
        label = "Remind: " + text[:LABEL]
    else:
        do = [{"type": "run", "argv": [os.path.join(SCRIPTS, "schedule"), "fire", row["id"]]}]
        label = ("Ask Claude: " if row.get("kind") == "claude" else "Schedule: ") + str(row.get("command"))[:LABEL]
    r = {"id": rid, "app": app, "row": row, "on": trigger, "do": do, "once": True, "by": row.get("by", "user"),
         "label": label, "created": created or row.get("added") or round(time.time(), 3)}
    if cond:
        r["if"] = cond
    return r


def note(row):
    """The banner's second line for a reminder the bus brings: when it was for (a time's needs no saying)."""
    if row.get("on") is None:
        return ""
    import events
    return events.describe({k: v for k, v in row.items() if k != "from"})   # fired, so its --from has come


def path():
    return rules_store.path()


def migrate(app, rules, legacy):
    """The old state file's rows into `rules` (rules.json, under its lock) → True when there was one, for the caller to
    write and rename *.migrated. A row already there (a crash between the two writes) isn't added twice."""
    if not legacy or not os.path.exists(legacy):
        return False
    have = {r.get("id") for r in rules}
    with timers.locked_rows(legacy, LEGACY_KEY[app]) as rows:
        for row in rows:
            if rule_id(app, row["id"]) not in have:
                rules.append(as_rule(app, copy.deepcopy(row)))
    return True


@contextlib.contextmanager
def locked_file(p=None, legacy=None):
    """The whole rules file as a list to change in place, under its lock, each old file of legacy ({app: path}) moved
    in first: for a migration that touches more than one app's rows at once (Mail's watches, plugins/mail/lib)."""
    p = p or path()
    before = mtime(p)
    with rules_store.locked(p) as rules:
        for app, old in (legacy or {}).items():
            if migrate(app, rules, old):
                # Written and renamed under the one lock: no claim can come between and see a row the old file gives
                # back
                rules_store.write(p, rules)
                os.replace(old, old + ".migrated")
        yield rules
    if mtime(p) != before:
        rules_store.tell_bus()   # after the lock: the broker reads the file at once


@contextlib.contextmanager
def locked(app, p=None, legacy=None):
    """The app's rows, as a list to change in place (as timers.locked_rows gave them from the old file): a row added
    becomes a rule, one removed goes, one changed has its rule made again. legacy: the old file, moved in first.
    Another app's rows (Mail's watches: rules_store.APPS) are added as whole rules by the app itself; here a changed
    one keeps its rule with the row replaced (claim, mark)."""
    with locked_file(p, {app: legacy} if legacy else None) as rules:
        mine = {r["row"]["id"]: r for r in rules if r.get("app") == app and usable(app, r.get("row"))}
        left = [r for r in rules if r.get("app") == app and r["id"] not in {m["id"] for m in mine.values()}]
        rows = [copy.deepcopy(r["row"]) for r in mine.values()]
        yield rows
        kept = []
        for row in rows:
            old = mine.get(row.get("id"))
            if app not in APPS:
                if old:
                    kept.append(old if old["row"] == row else {**old, "row": row})
            elif not usable(app, row):
                continue      # as locked_rows did: a row with neither a time nor an event can never run
            else:
                kept.append(old if old and old["row"] == row else as_rule(app, row, old and old.get("created")))
        rules[:] = [r for r in rules if r.get("app") != app] + left + kept     # left: broken by hand, kept to be fixed


def usable(app, row):
    """A row its command can read: an id, and for schedule's and remind's a time or an event."""
    return (isinstance(row, dict) and bool(row.get("id"))
            and (app not in APPS or isinstance(row.get("at"), (int, float)) or isinstance(row.get("on"), str)))


def mtime(p):
    try:
        return os.stat(p).st_mtime_ns
    except OSError:
        return None


def find(app, rid, p=None):
    """The row's rule as the file has it now, or None."""
    for r in rules_store.read(p):
        if r.get("app") == app and r["row"].get("id") == rid:
            return r
    return None


EARLY = 5                 # s a clock may be set back between a timer's firing and its row's claim


def put_off(row):
    """Whether the phone's Later moved this row to a time still to come (remind_answers.py, #5733): it has a timer for
    that, so whatever started it before leaves it alone. Only such a row is judged by the clock: another whose timer
    fired would be lost if the clock said "not yet"."""
    return bool(row.get("put_off")) and row.get("at", 0) > time.time() + EARLY


def mark(app, rid, p=None, **fields):
    """Sets fields on a waiting row (state="unlock"). False when it is gone (claimed, or cancelled) or put off."""
    with locked(app, p) as rows:
        r = next((r for r in rows if r["id"] == rid and not put_off(r)), None)
        if r is not None:
            r.update(fields)
    return r is not None


def claim(app, rid, p=None):
    """The row out of the file, for the caller alone to act on → the row, or None when another took it first or it was
    put off meanwhile (while the caller waited for the unlock, or for the Hub)."""
    with locked(app, p) as rows:
        r = next((r for r in rows if r["id"] == rid and not put_off(r)), None)
        if r is not None:
            rows.remove(r)
    return r


def take(app, rid, waits=True, p=None, locked_now=None, wait=None, disarm=None, **mark_fields):
    """claim, after the screen is unlocked when the row's action waits for it (remind, schedule): marked state "unlock"
    meanwhile, so the list says so and a session that ends first leaves it for the next login. → the row, or None:
    gone (cancelled, or another took it), or wait() gave up (it stays marked; the runner's never does).
    A reminder that comes late (the computer slept past it) asks the Hub first: the phone may have it, and its answer
    (remind_hub.settle, #5733).
    disarm(row id) stops an arrival's or a leaving's week timer once it is claimed (default: its systemd timer)."""
    if app == "remind":
        import remind_hub
        remind_hub.settle(rid, p)
        r = find(app, rid, p)
        if r is None:
            return None             # done on the phone
        # Since when it waits for the unlock: the phone hears of it then, and may answer that (remind_answers.py)
        mark_fields["waited"] = r["row"].get("waited") or round(time.time())
    if waits:
        if locked_now is None or wait is None:
            import actions
            locked_now, wait = locked_now or actions.screen_locked, wait or actions.wait_for_unlock
        if locked_now():
            if not mark(app, rid, p, state="unlock", **mark_fields):
                return None
            if app == "remind":     # its time came: the phone hears of it now, the banner after the unlock (#4361)
                r = find(app, rid, p)
                if r is not None and not r["row"].get("again"):
                    import remind_open
                    row = {k: v for k, v in r["row"].items() if k != "state"}
                    remind_open.came(rid, str(row.get("message") or ""), row=row)
            if not wait():
                return None
    r = claim(app, rid, p)
    if r is not None and r.get("on") in PLACED:   # its week's timer: it came
        (disarm or (lambda x: timers.disarm(unit(app, x))))(rid)
    return r
