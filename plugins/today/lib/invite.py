"""The morning invitation (#3287): `today invite`, which the default rule default:today.morning runs on day.first_unlock
(signals.json's sent_on). It doesn't open anything: it sends today.morning with the day's counts, whose notification
(the same entry's notify template) says "Good morning" and what the day has, with Open. Muted, neither runs.

On a light day it also starts Claude's suggestions in the background (suggest.py), so they are there when the window
opens: in a unit of its own, as the rule's runner is one and systemd ends a unit's processes with it.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import gather  # noqa: E402
import settings  # noqa: E402
import suggest  # noqa: E402

# The repo's own (Today is one of its plugins): its catalogue has today.morning's template for the fallback
SIGNALS = os.path.realpath(os.path.join(HERE, "../../../config/hypr/scripts/signals"))
TODAY = os.path.realpath(os.path.join(HERE, "../bin/today"))


def data(g):
    c = gather.counts(g)
    return {"date": g["date"], "summary": gather.summary(g), **{k: str(v) for k, v in c.items()}}


def emit(d):
    """today.morning on the bus, or its notification here when there is none (--or-notify)."""
    argv = [SIGNALS, "emit", "today.morning", "--src", "today", "--or-notify", *[f"{k}={v}" for k, v in d.items()]]
    return subprocess.run(argv, capture_output=True, text=True, timeout=20).returncode


def start_suggest():
    argv = [TODAY, "suggest", "-q"]
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("systemd-run"):
        try:
            if subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit", "nightdrive-today-suggest",
                               "--", *argv], timeout=20, **quiet).returncode == 0:
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    subprocess.Popen(argv, start_new_session=True, **quiet)


def invite():
    g = gather.gather()
    d = data(g)
    code = emit(d)
    if settings.read()["suggest"] and suggest.light(g) and suggest.read(g["date"]) is None:
        start_suggest()
    return d, code
