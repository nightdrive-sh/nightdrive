"""The photos whose originals are only in the cloud, for the index (index.py): the index is a cache, and what it knew of them can't
be read from this disk any more, so the record keeps it (state.py's away). By their places in the library, where the user has moved
them since (moved.py)."""
import contextlib
import sqlite3

from . import Stop, browse, conf, state


def told(root, since=None):
    """(a stamp, {place: what the index knew of it}), or (the stamp, None) when it is since; None when the library has no
    cloud. Stop when it can't be told"""
    got = conf.get(root)
    if not got:
        return None
    if got.get("reads"):
        return browse.told(got, since)
    p = state.path(got["id"])
    try:
        # Not State.open, which reads the whole record to check it: this is asked at each look at the library
        with contextlib.closing(sqlite3.connect(f"{p.absolute().as_uri()}?mode=rw", uri=True, timeout=20)) as db:
            st = state.State(db)
            stamp = f"{got['id']}:{st['away'] or 0}"
            return stamp, None if stamp == since else st.away()
    except (sqlite3.Error, ValueError) as e:
        raise Stop("state", f"What is only in the cloud can't be read: {e}") from None
