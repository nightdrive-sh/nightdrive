"""Fetching by itself: nightdrive-photos-icloud.timer runs `photos icloud fetch --auto` once an hour. It waits while this computer is offline
or on a metered network (a phone's), and longer each time after a run that failed.

How it has gone is in ~/.local/state/nightdrive/photos/icloud.json:
  last     the last run that ended well: {at, photos, known, bytes}
  stop     runs that didn't: {since, runs, until, told, kind, text}; told of once it has gone on for a day
  signin   Apple no longer takes the session: {since, until, told}. Told of once, at once. A look a day is all that is made after that, in
           case it was Apple's trouble: it has no password, so it can't be a try to sign in
  some     whether photos that don't come have been told of; which they are is in the ledger"""
import json
import time

from cloud import auto as cloud
from cloud import conf as states

from . import clock, conf, session, tell

RETRY, RETRY_MOST, DAY = 3600, 6 * 3600, 86400
RUNS = 4        # so many failed runs too: a computer that slept for a day after one has tried only that once
QUIET = ("held", "busy")
ASK = 60        # s between two looks at the network while a run goes on


def _file():
    return states.states() / "icloud.json"


def state():
    try:
        got = json.loads(_file().read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _network():
    return "offline" if not cloud._online() else "metered" if cloud._metered() else ""


def waits_for(got):
    """offline or metered while the timer's fetches wait for another network; "" when they don't, or are off (got: conf.get's)"""
    return _network() if got and got["auto"] else ""


def waits(root):
    """Why nothing is fetched by itself now; "" when it is time"""
    got = conf.get(root)
    if not got or not got["auto"]:
        return "automatic downloads are off"
    if not session.account():
        return "not signed in"
    f = state()
    for k in ("signin", "stop"):
        # A clock that has been set back doesn't hold it up for more than a day
        if k in f and clock.now() < f[k]["until"] <= clock.now() + DAY:
            return "it failed a while ago"
    return cloud.WHY.get(_network(), "")


def hold():
    """fetch.Run's: the network may change into a phone's during a run of hours"""
    asked, why = time.monotonic(), ""

    def held():
        nonlocal asked, why
        if time.monotonic() - asked >= ASK:
            asked, why = time.monotonic(), cloud.WHY.get(_network(), "")
        return why
    return held


def after(got, stop, failed, by_itself):
    """A run has ended. by_itself: nobody may have seen how, the timer's or one apart from the window that asked for it. failed: the ledger's photos that don't come. What is told is on record first, so it is told once"""
    if stop and (stop.kind in QUIET or stop.kind == "signin" and not session.account()):
        return
    f, say = state(), []
    if stop and stop.kind == "signin":
        one = f.setdefault("signin", {"since": clock.now(), "told": False})
        one["until"] = clock.now() + DAY
        if not one["told"]:
            one["told"] = True
            if by_itself:       # else the user has just seen it
                say = [(tell.signin, one["since"])]
    elif stop:
        one = f.setdefault("stop", {"since": clock.now(), "runs": 0, "told": False})
        one.update(runs=one["runs"] + 1, kind=stop.kind, text=str(stop))
        one["until"] = clock.now() + min(RETRY_MOST, RETRY * 2 ** min(one["runs"] - 1, 10))
        if not one["told"] and one["runs"] >= RUNS and clock.now() - one["since"] >= DAY:
            one["told"] = True
            say = [(tell.error, one["since"], str(stop))]
    else:
        f = {"last": {"at": clock.now(), **{k: got[k] for k in ("photos", "known", "bytes")}}, **({"some": True} if f.get("some") and failed else {})}
        old = [p for p in failed if clock.now() - p["since"] >= DAY and p["tries"] >= RUNS]
        if old and not f.get("some"):
            f["some"] = True
            many = "1 photo can't" if len(old) == 1 else f"{len(old)} photos can't"
            say = [(tell.error, old[0]["since"], f"{many} be downloaded from iCloud. {old[0]['file']}: {old[0]['why']}", len(old))]
    states.write(_file(), f)
    for tells, *what in say:
        tells(*what)


def chosen():
    """What comes was chosen anew: the first fetch of it doesn't wait for what failed before"""
    f = state()
    if "stop" in f:
        states.write(_file(), {k: v for k, v in f.items() if k != "stop"})


def signed():
    """Signed in, or out: what failed before says nothing any more"""
    f = state()
    states.write(_file(), {k: v for k, v in f.items() if k not in ("signin", "stop")})
