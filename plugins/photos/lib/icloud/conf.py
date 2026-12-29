"""Whether each library on this computer gets new photos from iCloud: ~/.config/nightdrive/photos-icloud.json, this computer's own and never
synced, as one computer fetches (docs/sync.md).

  {"/home/me/Pictures": {"since": "2026-12-27", "auto": true, "every": 30}}

since: photos added to iCloud from that day on; null for all of them. auto: whether the timer fetches (units.py), only once the user has
turned it on. every: how often it does, in minutes, one of EVERY."""
import datetime
import json
import os
import re
from pathlib import Path

from cloud import conf as cloud

from . import Stop

EVERY, USUAL = (15, 30, 60), 30
UNSET = "Photos doesn't download from iCloud yet: photos icloud signin, then photos icloud setup --since DATE (or --all)"


def file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/photos-icloud.json"


def _load():
    """A file that can't be read isn't one with no libraries: setup would write over it"""
    try:
        got = json.loads(file().read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Stop("setup", f"{file()} can't be read: {e}") from None
    if not isinstance(got, dict):
        raise Stop("setup", f"{file()} isn't a list of libraries.")
    return got


def get(root):
    """{"since", "auto", "every"}; None when nothing is fetched for the library"""
    got = _load().get(root)
    if got is None:
        return None
    if not isinstance(got, dict) or "since" not in got or not (got["since"] is None or isinstance(got["since"], str) and day(got["since"])):
        raise Stop("setup", f"{file()} has no usable day for {root}: photos icloud setup")
    return {"since": got["since"], "auto": got.get("auto") is True, "every": _every(got)}


def _every(got):
    return got["every"] if got.get("every") in EVERY else USUAL


def need(root):
    if not (got := get(root)):
        raise Stop("setup", UNSET)
    return got


def may(root):
    """One computer fetches a library: one that only looks at another's cloud would put its own copies beside those"""
    if cloud.reads(root):
        raise Stop("writer", "This computer only looks at a library that another one keeps. Download from iCloud on that one.")


def put(root, **what):
    had = _load()
    was = had.get(root) if isinstance(had.get(root), dict) else {}
    cloud.write(file(), {**had, root: {"since": was.get("since"), "auto": was.get("auto") is True, "every": _every(was), **what}})


def day(text):
    """The midnight here that a day begins with; None for no day"""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        return None
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return None


def begins(since):
    """since as iCloud's time, ms; 0 for all"""
    return int(day(since).timestamp() * 1000) if since else 0
