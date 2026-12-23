"""The episodes' sound on this computer (#5740): where one is read from, and those downloaded. Files in
~/.cache/nightdrive/podcasts/episodes, never synced: each device keeps its own.

One downloaded by hand stays until it is heard after that or removed: one heard before can be fetched to hear again. One that came because it is in Up Next (the window's setting)
goes also when it is no longer there, unless it is what plays. Heard on the phone counts: tidy() looks at the places.
"""
import os
import shutil
import time

import known
import merge
import store
import web

DOWNLOADS = "downloads.json"    # state: {episode: {"by": "hand" | "queue", "since": ms}}
MOST = 2 * 1024 ** 3            # bytes of one episode
ROOM = 1024 ** 3                # bytes left free on the disk
PIECE = 256 * 1024
TELL = 0.3                      # s between two words of how far a download is


def cache():
    return store._dir("XDG_CACHE_HOME", ".cache") / "nightdrive/podcasts"


def path(ep):
    if not merge.EPISODE.fullmatch(ep):
        raise store.Error("%s isn't an episode" % ep)
    return cache() / "episodes" / ep


def from_local(ep):
    """Whether its podcast's feed is one the user added on the local network: only then may its sound be there too."""
    return known.is_local(ep.partition("/")[0])


def reply(ep, url, headers=None):
    """The episode's address opened, and refused when a page came in the sound's place (a hotel's login, a lost file)."""
    r = web.stream(url, headers, from_local(ep))
    if r.headers.get_content_type() in ("text/html", "application/xhtml+xml"):
        r.close()
        raise store.Error("the server gave a web page, not the episode")
    return r


# --- Downloads ---

def have():
    """{episode: bytes} of those here."""
    out = {}
    for ep in store.read_state(DOWNLOADS):
        try:
            out[ep] = path(ep).stat().st_size
        except (OSError, store.Error):
            pass
    return out


def moment(ep):
    """Now (ms), or when it was last changed if that is later: another device's clock may be ahead."""
    return max(round(time.time() * 1000), store.place(ep)["at"])


def note(ep, by, since=0):
    """since: when it was asked for. Heard after that, it goes."""
    with store.locked():
        d = store.read_state(DOWNLOADS)
        if by is None:
            d.pop(ep, None)
        else:       # asked for by hand once, it stays so
            d[ep] = {"by": "hand" if (d.get(ep) or {}).get("by") == "hand" else by, "since": since or moment(ep)}
        store.write_state(DOWNLOADS, d)


def download(snap, by="hand", tell=lambda got, size: None):
    """Fetches an episode (its snapshot) whole; tell(bytes, of how many or 0) as it comes. One that broke off starts
    again: a server may put other ads in it the next time, and two halves of two versions don't fit together."""
    ep, to = snap["id"], path(snap["id"])
    if to.is_file():
        note(ep, by)
        return
    since = moment(ep)
    to.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = to.with_name("%s.%d.part" % (to.name, os.getpid()))
    try:
        with reply(ep, snap["url"]) as r, open(part, "wb") as f:
            size, got, told = int(r.headers.get("Content-Length") or 0), 0, 0
            if size > MOST:
                raise store.Error("it is too big (%d MB)" % (size >> 20))
            while data := r.read(PIECE):
                got += len(data)
                if got > MOST:
                    raise store.Error("it is too big")
                if shutil.disk_usage(part.parent).free < ROOM:
                    raise store.Error("the disk is nearly full")
                f.write(data)
                if time.monotonic() - told > TELL:
                    told = time.monotonic()
                    tell(got, size)
        if not got or size and got < size:
            raise store.Error("the connection was lost")
        os.replace(part, to)
    except OSError as e:
        raise store.Error(e.strerror or "the connection was lost") from None
    finally:
        part.unlink(missing_ok=True)
    note(ep, by, since)


def remove(ep):
    path(ep).unlink(missing_ok=True)
    note(ep, None)


def tidy():
    """Takes away the files no longer needed, and halves a killed download left."""
    noted, queued, now = store.read_state(DOWNLOADS), {e["id"] for e in store.queue()}, (store.now() or {}).get("id")
    for ep, how in noted.items():
        if not merge.EPISODE.fullmatch(ep):
            continue
        how = how if isinstance(how, dict) else {}
        by, p = how.get("by"), store.place(ep)
        if p["played"] and p["at"] > (how.get("since") or 0) or by == "queue" and ep not in queued and ep != now:
            remove(ep)
    for f in (cache() / "episodes").glob("*/*"):
        ep = "%s/%s" % (f.parent.name, f.name)
        if ep not in noted and time.time() - f.stat().st_mtime > 3600:      # an hour: another download may be writing it
            f.unlink(missing_ok=True)
