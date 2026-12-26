"""The reminders this computer has on the Hub, so the phone gets one while the computer sleeps or is off (#5733, plan
#3779). The service there (config/hub/rules) tells one this computer hasn't told a minute past its time.

The Hub's collection `remind`, here ~/.local/share/nightdrive/remind-hub (config/hub/lib/remind_rule.py syncs it), each
file written by one side only, so nothing is ever merged. HOST is phones.host(), ID the reminder's:
  service.json           by `nightdrive hub setup … rules on`: without it nothing here writes anything. It names the Hub
                         it is on (hub), as another one joined later has no service, and the one service that tells
                         (service: rules_setup.py)
  push/HOST.json         this computer's phones (phones.share)
  waiting/HOST/ID.json   {id, at, message}: a time reminder that waits, by this computer; gone once told or cancelled,
                         which is how the Hub knows not to tell it. One that waits for a location (#5736) has {on: arrive
                         | leave, place, since} for at: crossings before `since` don't count
  sent/HOST/ID.json      {id, at, sent, to: [device]}: the Hub's, what it told and to which phones
  answers/HOST/ID.json   {id, action: done | later, at, message, made}: a phone's Done or Later that couldn't reach this
                         computer (config/companion/protocol.md); this computer does it and takes the file away
  places/HOST/DEVICE.json  {device, places}: a phone's arrivals and leavings that couldn't reach this computer (#5790,
                         config/hypr/scripts/place_report.py), done and taken away here. Needs no service: the phone
                         writes it on the Hub this computer names. The service tells the waiting reminders by it
  rules/HOST/ID.json, ran/HOST/ID.json, came/HOST.json   the rules that run there, their runs, and the phone's
                         crossings this computer heard, for the ones on a location (rules_hub.py)

- Only a time's reminders and a location's go there: a wake and a login happen on this computer, and a comeback of one
  closed here (again) was seen here. One that waits for the unlock (state) is told already: the phone heard as it came.
- mirror writes them from the rules under the rules' own lock (rules_file.locked calls it for every write), so an older
  look at the rules never brings a cancelled one back. kick then sends them by itself: the live service would too, but
  just after waking it may wait a minute for a connection that died in the sleep.
- One that comes late (LATE: the computer slept past it) asks the Hub first (settle), before anything is shown: it is
  marked late, which takes its file away so the Hub doesn't tell it any more, then a sync brings what the Hub told and
  the phone answered. Done there, it never shows; Later there, it waits again; told there, the phone isn't told twice
  (told). Without the Hub in WAIT seconds it is shown as it is. A location's always asks: the laptop opened at home
  doesn't know that the phone came there before it, and that the Hub told it.
Nothing here may stop a reminder: every way in catches its own errors.
"""
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
CLI = os.path.realpath(os.path.join(HERE, "../hub/lib/cli.py"))
sys.path.append(os.path.realpath(os.path.join(HERE, "../companion/lib")))     # last: none of its names hide ours
import phones  # noqa: E402

LATE = 20                 # s past its time from which a reminder asks the Hub first; well under the Hub's own minute
WAIT = float(os.environ.get("NIGHTDRIVE_REMIND_HUB_WAIT") or 20)     # s for the Hub to answer, a waking Wi-Fi included
KICK_WAIT = 45            # s a change's own sync keeps trying: the Hub tells one at a minute past
MESSAGE = 300             # characters: what a push carries (phones.BODY)


def folder():
    # Under the home whatever XDG_DATA_HOME says, as the Hub's rule has it
    return os.environ.get("REMIND_HUB_DIR") or os.path.expanduser("~/.local/share/nightdrive/remind-hub")


def service():
    """service.json, {} without one."""
    return phones.read(os.path.join(folder(), "service.json"), {})


def hub_id():
    """The id of the Hub this computer syncs with, None before its first sync or without one."""
    conf = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return phones.read(os.path.join(conf, "nightdrive/hub.json"), {}).get("server")


def on():
    s, hub = service(), hub_id()
    return bool(s.get("on")) and bool(hub) and s.get("hub") == hub


def file(kind, rid):
    return os.path.join(folder(), kind, phones.host(), rid + ".json")


def ids(kind):
    try:
        names = os.listdir(os.path.join(folder(), kind, phones.host()))
    except OSError:
        return []
    return sorted(n[:-5] for n in names if n.endswith(".json") and phones.REMIND_ID.fullmatch(n[:-5]))


def drop(kind, rid):
    try:
        os.unlink(file(kind, rid))
        return True
    except FileNotFoundError:
        return False


def is_time(row):
    at = row.get("at")
    return "on" not in row and isinstance(at, (int, float)) and not isinstance(at, bool)


def is_placed(row):
    """It waits for a location, which the phone may come to with this computer off."""
    return row.get("on") in ("arrive", "leave") and isinstance(row.get("place"), str)


def since(row):
    """From when a location's counts, as its rule has it (rules_rows.as_rule)."""
    return int(row.get("from") or row.get("added") or 0)


def waits(row):
    """Whether the Hub is to tell this row if the computer doesn't."""
    return ((is_time(row) or is_placed(row)) and not row.get("again") and not row.get("state") and not row.get("late")
            and isinstance(row.get("id"), str) and bool(phones.REMIND_ID.fullmatch(row["id"])))


def mirror(rules):
    """The folder's waiting files made the rules' (the list under the rules' lock, which the caller holds) → whether
    anything changed."""
    rows = {}
    if on():
        rows = {r["row"]["id"]: r["row"] for r in rules
                if r.get("app") == "remind" and isinstance(r.get("row"), dict) and waits(r["row"])}
    import rules_hub
    changed = rules_hub.mirror(rules)
    for rid, row in rows.items():
        when = {"at": int(row["at"])} if is_time(row) else {"on": row["on"], "place": row["place"], "since": since(row)}
        changed |= phones.write(file("waiting", rid), {"id": rid, **when,
                                                       "message": str(row.get("message") or "Reminder")[:MESSAGE]})
    for rid in ids("waiting"):
        if rid not in rows:
            changed |= drop("waiting", rid)
    return changed


def rules_path():
    return os.path.expanduser("~/.local/state/nightdrive/rules.json")     # rules_store.path()


def written(p, rules):
    """rules_file.locked wrote rules to p: mirrored when it is the user's own file (not a test's, nor another list kept
    the same way) → whether to kick once the lock is let go."""
    if p != rules_path() or not os.path.isdir(folder()):
        return False
    try:
        return mirror(rules)
    except Exception as e:      # noqa: BLE001: the Hub's copy mustn't cost the reminder itself
        print(f"remind: the Hub's copy: {e!r}", file=sys.stderr, flush=True)
        return False


def refresh():
    """After a sync: the service turned on or off, on any computer, and whatever a crash left between the rules and the
    folder. A no-op when nothing differs."""
    if not os.path.isdir(folder()):
        return
    import rules_file
    share_phones()
    with rules_file.locked(rules_path()) as rules:
        mirror(rules)
    import rules_hub
    rules_hub.finish()


def share_phones():
    """This computer's phones for the service (Companion calls it as one subscribes or goes)."""
    if on():
        return phones.share(folder())
    try:
        os.unlink(os.path.join(folder(), "push", phones.host() + ".json"))
        return True
    except OSError:
        return False


def leave():
    """This computer leaves the Hub: nothing of its own stays there, or the Hub would go on telling its reminders →
    whether there was something."""
    mine = [drop(kind, x) for kind in ("waiting", "rules", "answers", "places") for x in ids(kind)]
    for kind in ("push", "came"):
        try:
            os.unlink(os.path.join(folder(), kind, phones.host() + ".json"))
            mine.append(True)
        except OSError:
            pass
    return any(mine)


def sync_argv(wait):
    return [sys.executable, "-I", CLI, "sync", "--quiet", "--only", "remind", "--wait", str(int(wait))]


holding = False           # while settle marks the late ones: it syncs itself, a kick beside it would only make it wait


def kick():
    """A sync of the reminders alone, on its own: nothing waits for it. In a scope of its own, as the rule's runner that
    told one is a unit whose end takes its children with it."""
    if holding or os.environ.get("NIGHTDRIVE_HUB_NO_TIMER"):       # the tests' devices sync when told
        return
    try:
        import actions
        subprocess.Popen(actions.own_scope(sync_argv(KICK_WAIT)), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as e:      # noqa: BLE001
        print(f"remind: the Hub's copy: {e!r}", file=sys.stderr, flush=True)


def ask():
    """One sync now, waited for: what the Hub told and the phone answered comes, and the answers are done here
    (remind_rule.after_sync)."""
    try:
        subprocess.run(sync_argv(WAIT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=WAIT + 15)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"remind: the Hub didn't answer: {e!r}", file=sys.stderr, flush=True)


def settle(rid=None, p=None, now=None):
    """Before a late one is told (rid; None: each that is, at login), or one of a location: the Hub asked first. The caller
    then takes the rows as the rules have them: gone (Done on the phone), or at a new time (Later). → whether it asked."""
    global holding
    try:
        if p not in (None, rules_path()) or not on():
            return False
        import rules_rows       # it puts hypr/scripts on the path, for events
        import events
        now = time.time() if now is None else now
        late, holding = [], True

        def asks(r):
            if is_placed(r):        # at login only the ones told now: their week is over
                return rid is not None or (events.deadline(r) or now) <= now
            return is_time(r) and r["at"] + LATE < now
        with rules_rows.locked("remind") as rows:
            for r in rows:
                if (rid is None or r["id"] == rid) and not r.get("again") and asks(r):
                    late.append(r["id"])
                    r["late"] = True
        holding = False
        if late:
            ask()
        return bool(late)
    except Exception as e:      # noqa: BLE001
        print(f"remind: the Hub: {e!r}", file=sys.stderr, flush=True)
        return False
    finally:
        holding = False


def told_at(row):
    """When the Hub told this location's reminder on a phone, as its sent file says, or None."""
    s = phones.read(file("sent", str(row.get("id"))), {}) if on() else {}
    at = s.get("at")
    return at if number(at) and at >= since(row) and isinstance(s.get("to"), list) and s["to"] else None


def told_there(rows):
    """The ids of the locations' reminders a phone has from the Hub and that still wait here. This computer may never hear
    of that coming (the phone left again before it woke), so they are told by this and not by the next coming."""
    return [r["id"] for r in rows if is_placed(r) and not r.get("again") and not r.get("state") and told_at(r)]


def show_told():
    """After a sync: those shown here, open until Done. Each by `remind fire`, on its own, as it may wait for the unlock.
    Before the session's bus is up they wait for the login's restore."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not on() or not ids("sent") or not base or not os.path.exists(os.path.join(base, "nightdrive/signals.sock")):
        return
    import rules_rows
    import actions
    with rules_rows.locked("remind") as rows:
        # late: settle has it already, and its own sync comes here too
        mine = [i for i in told_there(rows) if not any(r["id"] == i and r.get("late") for r in rows)]
    for rid in mine:
        subprocess.Popen(actions.own_scope([os.path.join(rules_rows.SCRIPTS, "remind"), "fire", rid]),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def told(row):
    """What remind.came says of a phone that knows already (config/companion/lib/pushwatch.py): {} when none does. row:
    the reminder's as it was claimed, or None (a rule's). A comeback always goes."""
    if not row or row.get("again"):
        return {}
    if row.get("state") == "unlock":
        return {"told_by": "lock"}      # it went as this one began to wait for the unlock (rules_rows.take)
    if not is_time(row) and not (is_placed(row) and told_at(row)):
        return {}
    s = phones.read(file("sent", str(row.get("id"))), {}) if on() else {}
    to = s.get("to")
    if is_time(row) and s.get("at") != int(row["at"]) or not isinstance(to, list) or not to:
        return {}
    return {"told_by": "hub", "told_to": [d for d in to if isinstance(d, str) and phones.REMIND_ID.fullmatch(d)]}


ANSWER_AHEAD = 8 * 24 * 3600      # the furthest a Later may be: a reminder's own week, and a day for clocks


def answers():
    """The phone's answers that came for this computer's reminders: [(id, answer or None when it isn't one)]."""
    out = []
    for rid in ids("answers"):
        a = phones.read(file("answers", rid), {})
        out.append((rid, a if valid_answer(a) else None))
    return out


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e11


def valid_answer(a, now=None):
    now = time.time() if now is None else now
    if not isinstance(a, dict) or not number(a.get("made")):
        return False
    if a.get("action") == "done":
        return True
    return a.get("action") == "later" and number(a.get("at")) and a["at"] < now + ANSWER_AHEAD
