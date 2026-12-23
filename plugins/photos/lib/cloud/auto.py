"""Uploads by themselves: nightdrive-photos-cloud.timer runs `photos cloud upload --auto` every 15 minutes, which looks at the
library, asks nothing of the cloud when nothing has changed, and sends what is new. It waits while this computer is offline or on
a metered network (a phone's), asked again between two batches, and, after a run that didn't go well, longer each time, up to
RETRY_MOST. When it was only some photos that couldn't go, it is those that wait, and new ones go as always.

How long that has gone on is in ~/.local/state/nightdrive/photos/failing-CLOUD.json, beside the record, as the record may be what
is broken: {"since": …, "runs": 4, "until": …, "told": ["error"], "some": false}. some: only some photos couldn't go. By it tell.py tells the user, once for each time."""
import contextlib
import json
import subprocess
import sys
import time

import library

from . import Stop, conf, fetch, keep, state, tell

RETRY, RETRY_MOST = 900, 7200   # s until the next try after a run that failed, twice as long each time
WHY = {"offline": "this computer is offline", "metered": "this network is metered", "off": "sending by itself is turned off"}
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


def failing(cloud):
    """{since, runs, until, told, some}: since when no run has gone well; None when the last one did"""
    try:
        got = json.loads(_file(cloud).read_text())
        return {"since": int(got["since"]), "runs": int(got["runs"]), "until": int(got["until"]), "told": list(got["told"]),
                "some": got.get("some") is True}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def due(cloud):
    """Whether what failed last time is to be tried again now; when that was some photos, the others go in any case"""
    f = failing(cloud)
    # A clock that has been set back doesn't hold it up for more than the longest wait
    return not f or not now() < f["until"] <= now() + RETRY_MOST


def after(set_up, got, stop, patient=False):
    """An upload has ended. The user is told of a full cloud at once, and of anything else once it has gone on for a day.
    patient: one that left alone those that couldn't go last time"""
    cloud = set_up["id"]
    if stop and stop.kind in QUIET:
        return
    if not stop and not got["failed"]:
        with contextlib.suppress(OSError):
            _file(cloud).unlink()
        return
    if patient and not stop:        # they haven't been tried
        return
    f = failing(cloud) or {"since": now(), "runs": 0, "told": []}
    f["runs"], f["some"] = f["runs"] + 1, not stop
    f["until"] = now() + min(RETRY_MOST, RETRY * 2 ** min(f["runs"] - 1, 10))
    f["told"] += tell.failing(set_up["remote"], f, got["failed"], stop, now())
    conf.write(_file(cloud), f)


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
