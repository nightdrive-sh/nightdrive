"""`places check`: notices arriving at and leaving places (Dashboard #3277) and tells the signal bus. The rules are
place_rules.py's; this file keeps their state, arms the timer for a pending leaving, and sends the events.

Who calls it: net-watch, when the active connections change and at sleep and waking (--sleep, --wake); autostart.lua at
login (--wake: the computer may have been shut down elsewhere) and at each unlock; and its own leave timer.

- The state is ~/.local/state/nightdrive/places-seen.json (place → here, last_seen, missing_since), changed under a lock:
  net-watch may start two checks at once. The events run after the lock is let go, so a slow one holds no other check.
- A pending leaving gets a transient systemd timer (timers.arm) that runs `places check` again at its moment. Its unit
  has the moment in its name: the timer's own check arms the next one while its service still runs, and systemd won't
  start a unit of a name that is running. The one armed before is stopped, so only one waits.
- Remind and Schedule hear it from the bus (#3762): their rows are rules on place.arrive and place.leave
  (config/signals/rules_rows.py). Each event is said in the journal too (tag nightdrive-places).
- The signal bus (#3758): place.arrive and place.leave {place, by: wifi | phone} for each event, and the state
  place.current {place, was} ("" at no known place) when it changes, or when the bus started after it was last told (its
  socket is newer), so a restarted bus knows it again at the next check. place.current is the computer's place only: a
  rule that starts something on it at work (Lan Mouse) mustn't when only the phone is there. The phone's is
  place.phone, told once some phone watches a place (place_report.py takes what the phones say).
"""
import contextlib, fcntl, json, os, syslog, time

import net_signals
import place_phone
import place_rules
import places
import timers

SCRIPTS = os.path.dirname(os.path.realpath(__file__))
UNIT = "nightdrive-places-leave"     # the leave timer's units: UNIT-<unix time>
TAG = "nightdrive-places"            # the journal's tag (journalctl -t nightdrive-places)


def state_path():
    return os.path.expanduser("~/.local/state/nightdrive/places-seen.json")


def log(text):
    syslog.openlog(TAG)
    syslog.syslog(syslog.LOG_INFO, text)


def read_state():
    """The state to look at only; {} when missing or broken."""
    try:
        with open(state_path()) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


@contextlib.contextmanager
def locked_state():
    """The state as a dict to change in place, under a lock; written back atomically. A missing or broken file is {}."""
    p = state_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_state()
        yield state
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, p)


def arm(at):
    """The leave timer at `at` (None: none). → the unit armed, or None."""
    unit = f"{UNIT}-{int(at)}"
    # A second late: the check it runs must find the hold over, never a second short of it
    ok, err = timers.arm(unit, int(at) + 1, "Nightdrive: has this computer left a place?",
                         [os.path.join(SCRIPTS, "places"), "check"])
    if not ok:
        log(f"leave timer at {int(at)}: {err}")
        return None
    return unit


def bus_started():
    """When the bus's stream socket was made: its start, or 0 when it isn't running."""
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    try:
        return os.stat(os.path.join(base, "nightdrive", "signals.sock")).st_mtime
    except OSError:
        return 0


def to_bus(topic, data, kind="event", ts=None):
    return net_signals.send(topic, data, kind, src="places", ts=ts)


def tell_state(state, topic, place, key, now, send, started):
    """A state topic when it changed, or when the bus started after it was last told; kept as key, key_at. was: the
    place before the change, the same place when it is only told again: a rule on leaving asks for it."""
    if place != state.get(key) or started > state.get(key + "_at", 0):
        send(topic, {"place": place, "was": state.get(key) or ""}, "state")
        state[key], state[key + "_at"] = place, now


def tell_bus(state, events, here, now, send=None, started=None):
    """The Wi-Fi's events, place.current and place.phone to the bus; what it was told is kept in the state."""
    send = send or to_bus
    for kind, name in events:
        send("place." + kind, {"place": name, "by": "wifi"})
    started = bus_started() if started is None else started
    tell_state(state, "place.current", here[0] if here else "", "told", now, send, started)
    tell_phone(state, now, send, started)


def tell_phone(state, now, send, started):
    """place.phone, once a phone watches something: the first place it is at, in places.json's order."""
    at = place_phone.here(state, [r["name"] for r in places.load()])
    if place_phone.phones(state) or state.get("told_phone"):
        tell_state(state, "place.phone", at[0] if at else "", "told_phone", now, send, started)


def check(event=None, now=None, wifi=None, arm=arm, disarm=timers.disarm, bus=tell_bus):
    """One check. event: None, "sleep" or "wake". arm, disarm and bus are the tests' to replace.
    → {event, wifi, here, events: [{event, place}], next_check}"""
    now = int(time.time()) if now is None else now
    wifi = places.current_wifi() if wifi is None else wifi
    rows = places.load()
    with locked_state() as state:
        events, due = place_rules.step(state, rows, wifi, now, event)
        place_phone.tidy(state, {r["name"] for r in rows}, now)
        before = state.get("timer")
        unit = before
        if due is None or before != f"{UNIT}-{int(due)}":
            if before:
                disarm(before)
            unit = arm(due) if due is not None else None
        state["timer"] = unit
        here = place_rules.here(state)
        bus(state, events, here, now)
    for kind, name in events:
        log(f"{kind} {name}")
    return {"event": event, "wifi": wifi, "here": here,
            "events": [{"event": k, "place": n} for k, n in events],
            "next_check": due}


def text(result):
    """The check's result for a person: where it is, what happened."""
    lines = [f"{'Arrived at' if e['event'] == 'arrive' else 'Left'} {e['place']}" for e in result["events"]]
    lines.append("Here: " + (", ".join(result["here"]) or "no known location"))
    if result["next_check"]:
        lines.append("Checks again at " + timers.clock(result["next_check"]) + " (a location's network has gone)")
    return "\n".join(lines)
