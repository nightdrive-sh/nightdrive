"""Uploads by themselves: nightdrive-photos-cloud.timer runs `photos cloud upload --auto` every 15 minutes, which looks at the
library, asks nothing of the cloud when nothing has changed, and sends what is new. It waits while this computer is offline or on
a metered network (a phone's), asked again between two batches, and, after a run that didn't go well, longer each time, up to
RETRY_MOST. When it was only some photos that couldn't go, it is those that wait, and new ones go as always.

How long that has gone on is in ~/.local/state/nightdrive/photos/failing-CLOUD.json, beside the record, as the record may be what
is broken: {"stop": {"since": …, "runs": 4, "until": …, "told": ["error"]}, "some": …}. stop: whole runs that ended so; some: runs
that went well but for some photos. Each has its own time and is told of by itself (tell.py), so a photo that never goes doesn't
hide that nothing goes."""
import contextlib
import json
import subprocess
import sys
import time

import library

from . import Stop, conf, fetch, keep, state, tell

RETRY, RETRY_MOST = 900, 7200   # s until the next try after a run that failed, twice as long each time
WHY = {"offline": "this computer is offline", "metered": "this network is metered", "off": "uploading by itself is turned off"}
QUIET = ("held", "busy")        # Stops that say nothing of how the cloud is


def now():
    return int(time.time())


# ── Whether now is the time ──

def _online():
    if str(library.SCRIPTS) not in sys.path:
        sys.path.append(str(library.SCRIPTS))
    import unit_failed
    return unit_failed.online()


def _metered():
    """As NetworkManager has it, its guess too, by which a phone's hotspot is one"""
    try:
        r = subprocess.run(["busctl", "--system", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                            "org.freedesktop.NetworkManager", "Metered"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.split() in (["u", "1"], ["u", "3"])


def hold(set_up):
    """offline, metered, or "" when the cloud can be sent to; a folder on this computer or its disks always can"""
    if set_up["remote"].startswith("/"):
        return ""
    return "offline" if not _online() else "metered" if _metered() else ""


def waits(root):
    """Why a run of its own sends nothing now, in a word of WHY; "" when it does"""
    got = conf.get(root)
    return "off" if not got or got.get("auto") is False else hold(got)


# ── How it has gone ──

def _file(cloud):
    return conf.states() / f"failing-{cloud}.json"


def _load(cloud):
    try:
        got = json.loads(_file(cloud).read_text())
        return {k: {"since": int(got[k]["since"]), "runs": int(got[k]["runs"]), "until": int(got[k]["until"]), "told": list(got[k]["told"])}
                for k in ("stop", "some") if k in got}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def failing(cloud, which="stop"):
    """{since, runs, until, told}: since when no run has gone well, or for some photos; None when the last one did"""
    return _load(cloud).get(which)


def due(cloud, which="stop"):
    """Whether what failed last time is to be tried again now"""
    f = failing(cloud, which)
    # A clock that has been set back doesn't hold it up for more than the longest wait
    return not f or not now() < f["until"] <= now() + RETRY_MOST


def after(set_up, got, stop, patient=False):
    """An upload has ended. The user is told of a full cloud at once, and of anything else once it has gone on for a day.
    patient: one that left alone those that couldn't go last time"""
    cloud = set_up["id"]
    if stop and stop.kind in QUIET:
        return
    had = _load(cloud)
    f = dict(had)
    if not stop:
        f.pop("stop", None)
        if not got["failed"]:
            f.pop("some", None)
    if stop or got["failed"] and not patient:       # a patient run hasn't tried them
        which = "stop" if stop else "some"
        one = f[which] = f.get(which) or {"since": now(), "runs": 0, "told": []}
        one["runs"] += 1
        one["until"] = now() + min(RETRY_MOST, RETRY * 2 ** min(one["runs"] - 1, 10))
        one["told"] = one["told"] + tell.failing(set_up["remote"], one, got["failed"], stop, now())
    if f:
        conf.write(_file(cloud), f)
    else:
        with contextlib.suppress(OSError):
            _file(cloud).unlink()


def brought(source, db):
    """Photos that are to be kept here and are only in the cloud, as their fetch was cut short: here"""
    cloud, failed = conf.need(source.root)["id"], []
    with contextlib.suppress(Stop):
        for f in keep.away(cloud):
            if waits(source.root):          # a phone's network may have come meanwhile
                return
            failed += fetch.fetch(source, db, [f])["failed"]
        with state.beside(cloud) as st:
            if failed or st["not_come"]:
                st["not_come"] = failed
