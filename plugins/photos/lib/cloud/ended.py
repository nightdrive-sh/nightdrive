"""How the last run ended when the record can't tell: a rebuild has none to write to, and an upload may stop before it opens it
(no rclone). What the window started has nobody at its stderr, so this is where its row finds why nothing came of it.

  ~/.local/state/nightdrive/photos/ended-CLOUD.json    {"last": {"what": "rebuild", "kind": "unreachable", "text": …}, "unread": …}

last goes when an upload, verify or rebuild goes well. unread is that a verify or rebuild couldn't read every file, which only the
same run done whole takes back. Without either there is no file."""
import contextlib
import json
import sqlite3

import library

from . import Stop, conf

QUIET = ("busy", "held", "mismatch")        # nothing was wrong with the run; a mismatch is on record, by its photos


def _file(cloud):
    return conf.states() / f"ended-{cloud}.json"


def _load(cloud):
    try:
        got = json.loads(_file(cloud).read_text())
        return {k: {n: str(got[k][n]) for n in ("what", "kind", "text")} for k in ("last", "unread") if k in got}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def read(cloud):
    got = _load(cloud)
    return got.get("last") or got.get("unread")


def note(cloud, what, stop):
    """stop: the Stop that ended an upload, verify or rebuild, or None"""
    had = _load(cloud)
    now = dict(had)
    if stop and stop.kind not in (*QUIET, "unread"):
        now["last"] = {"what": what, "kind": stop.kind, "text": str(stop)}
    elif not stop or stop.kind in ("mismatch", "unread"):
        now.pop("last", None)
        if had.get("unread", {}).get("what") == what:
            del now["unread"]
        if stop and stop.kind == "unread":
            now["unread"] = {"what": what, "kind": "unread", "text": str(stop)}
    with contextlib.suppress(OSError):          # it is only told
        if not now:
            _file(cloud).unlink(missing_ok=True)
        elif now != had:
            conf.write(_file(cloud), now)


@contextlib.contextmanager
def noted(cloud, what):
    """A run that raises what ended it, as one does whose fault is outside the record"""
    try:
        yield
    except (Stop, OSError, sqlite3.Error, library.LibraryError) as e:
        note(cloud, what, e if isinstance(e, Stop) else Stop("failed", str(e)))
        raise
