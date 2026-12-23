"""Feeds fetched by this computer: a podcast looked at or subscribed to, and every subscription where no Hub does it
(store.hub_fetches), by nightdrive-podcasts-fetch.timer and `podcasts fetch`. The Hub's own service
(hub/podcasts/fetcher.py there) does the same for all devices, and both write the same bytes for the same feed."""
import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor

import known
import podfeed
import store
import web

TOGETHER = 6            # feeds fetched at once
TAGS = "fetch.json"     # state: {podcast: {etag, modified, wrote, hash}}: hash is the file they go with
DAY = 86400
# Whether an address on the local network may be read: the user's own may. Claude's calls and what it suggests turn it off
# (public_only): an address that comes from a directory or a page mustn't reach what only this network can
_local = True


def public_only():
    """For the rest of this process, only the public web. The tests' feeds are on 127.0.0.1, which they say."""
    global _local
    _local = os.environ.get("NIGHTDRIVE_PODCASTS_TEST_LOCAL") == "1"


def load(url, etag="", modified=""):
    """(the feed's file, etag, modified), from an address the user gave or subscribed to. Raises web.NotModified."""
    address = podfeed.feed_url(url)
    if not address:
        raise store.Error("%s isn't a web address" % url)
    saw = []
    data, etag, modified = web.fetch(address, etag, modified, local=_local, saw=saw.append)
    try:
        doc = podfeed.parse(data, address)
    except podfeed.NotAFeed as e:
        raise store.Error("%s: %s" % (address.partition("?")[0], e)) from None
    known.keep_feed(doc["id"], address, saw[0])
    return doc, etag, modified


def keep(pid, doc, wrote):
    """Writes a feed's file when it says something new; whether it was written or is the same. New tokens in its addresses
    alone are written once a day, as the Hub's service does."""
    path = "feeds/%s.json" % pid
    old = store.read(path)
    if old == doc:
        return True
    if old and time.time() - wrote < DAY:
        try:
            if podfeed.without_queries(old) == podfeed.without_queries(doc):
                return False
        except (KeyError, TypeError, AttributeError):       # another version's file
            pass
    store.write_file(store.root() / path, podfeed.dump(doc))
    return True


def file_hash(pid):
    try:
        return hashlib.sha256((store.root() / ("feeds/%s.json" % pid)).read_bytes()).hexdigest()
    except OSError:
        return ""


def _one(pid, url, tags):
    """(pid, load's answer or None, why it failed or "", whether nothing answered at all)"""
    # A sync may have put another version of the feed in place: a 304 would keep that one
    if not tags.get("hash") or tags["hash"] != file_hash(pid):
        tags = {}
    try:
        return pid, load(url, tags.get("etag", ""), tags.get("modified", "")), "", False
    except web.NotModified:
        return pid, None, "", False
    except store.Error as e:
        return pid, None, str(e).partition(": ")[2] or str(e), isinstance(e, store.Offline)
    except Exception as e:      # one feed's trouble mustn't end the others'
        return pid, None, "it can't be read (%s)" % type(e).__name__, False


def fetch(pids=None):
    """Every subscription's feed (or these). Returns {podcast: why it failed}."""
    with store.locked():
        subs = {pid: store.read("subs/%s.json" % pid) for pid in store.ids("subs")}
    all_tags = store.read_state(TAGS)
    todo = [(pid, d["feed"], all_tags.get(pid, {})) for pid, d in subs.items()
            if d and (pids is None or pid in pids)]
    with ThreadPoolExecutor(TOGETHER) as pool:
        got = list(pool.map(lambda t: _one(*t), todo))
    errors = {pid: why for pid, _, why, _ in got if why}
    # Nothing answered anywhere: this computer is offline, and no feed failed
    offline = bool(got) and all(silent for _, _, _, silent in got)
    with store.locked():
        still = set(store.ids("subs"))
        tags = {pid: t for pid, t in store.read_state(TAGS).items() if pid in still}
        for pid, new, _, _ in got:
            if new and pid in still:
                doc, etag, modified = new
                was = tags.get(pid, {}).get("wrote", 0)
                if keep(pid, doc, was):
                    tags[pid] = {"etag": etag, "modified": modified, "wrote": int(time.time()), "hash": file_hash(pid)}
        store.write_state(TAGS, tags)
        # Where the Hub fetches, both are its to do: a feed here without its subscription may be one a sync is bringing
        if not store.hub_fetches():
            # Only the feed is ended: its subscription may be gone by accident, and then comes back from the Hub
            alone = ["feeds/%s.json" % pid for pid in set(store.ids("feeds")) - still]
            store.set_ended(add=alone)
            for path in alone:
                store.remove(path)
        if not offline and not store.hub_fetches():
            tell(errors, still if pids is None else set(pids))
    return errors


def tell(errors, looked):
    """fetcher.json's failures as this computer found them, for every device: written only when they change."""
    old = store.read(store.merge.FETCHER) or {}
    was = old.get("errors") or {}
    now = {pid: e for pid, e in was.items() if pid not in looked}
    for pid, why in errors.items():
        same = isinstance(was.get(pid), dict) and was[pid].get("why") == why
        now[pid] = was[pid] if same else {"why": why, "since": int(time.time())}
    if now != was:
        store.write(store.merge.FETCHER, {"v": 1, "by": store.host(), "at": int(time.time()), "errors": now})
