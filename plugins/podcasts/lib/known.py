"""What this computer remembers of podcasts not subscribed to (#5740), so that what was done to one of their episodes can
be undone, and the podcast found again, once the episode is in no list any more. State, never synced:

    episodes.json {episode: {"t": when, "e": its snapshot}}, the last ones something was done to
    feeds.json    {podcast: {"t": when, "feed": address, "local": whether its feed came from the local network}}

`local` is what the fetch itself saw. Asked of the name again later, the feed's owner could answer with an address in this
network, and have its episodes and pictures read from there.
"""
import ipaddress
import time
from urllib.parse import urlsplit

import store

SEEN, FEEDS = "episodes.json", "feeds.json"     # not seen.json: that is news.py's, which writes it whole
MOST = 300      # of each: the oldest go


def _keep(name, new):
    """With the store locked."""
    d = store.read_state(name)
    d.update(new)
    d = {k: v for k, v in d.items() if isinstance(v, dict)}
    for k in sorted(d, key=lambda k: d[k].get("t") or 0)[:-MOST]:
        del d[k]
    store.write_state(name, d)


def keep_episodes(snaps):
    """Those of podcasts not subscribed to: the others are found in their feeds. With the store locked."""
    subs = set(store.ids("subs"))
    new = {e["id"]: {"t": int(time.time()), "e": e} for e in snaps if e and e["id"].partition("/")[0] not in subs}
    if new:
        _keep(SEEN, new)


def episode(ep):
    e = (store.read_state(SEEN).get(ep) or {}).get("e")
    return e if store.merge.episode(e) and e["id"] == ep else None


def keep_feed(pid, feed, local):
    """Takes the lock, when there is something new."""
    was = store.read_state(FEEDS).get(pid) or {}
    if (was.get("feed"), was.get("local")) != (feed, local):
        with store.locked():
            _keep(FEEDS, {pid: {"t": int(time.time()), "feed": feed, "local": local}})


def feed(pid):
    """Its address, "" when it was never looked at here."""
    f = (store.read_state(FEEDS).get(pid) or {}).get("feed")
    return f if isinstance(f, str) else ""


def is_local(pid):
    """Whether its feed is one the user gave on their local network: fetched from there, or its address says so itself."""
    if (store.read_state(FEEDS).get(pid) or {}).get("local") is True:
        return True
    host = urlsplit((store.read("subs/%s.json" % pid) or {}).get("feed") or feed(pid)).hostname or ""
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return host == "localhost" or host.endswith(".localhost")
