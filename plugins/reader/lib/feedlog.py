"""When each feed was added, renamed or removed (#6375), for the Hub's sync: feeds.json itself is a plain list the user may
edit by hand, and says nothing of what is gone from it. In state.json:

    state["feeds"], state["order"]      as in the Hub's feeds.json (merge.py): every feed there has been, with its times
    state["listed"]                     [[feed, title]]: feeds.json as last seen

What differs from `listed` was changed since, by a command here or by hand, and counts as changed now (note). A feeds.json
that is missing isn't a user who removed everything: it was lost, and is written again from the log."""
import contextlib
import os
import time

import merge
import store

LONG_AGO = 1            # `at` of the feeds from before there was a log: any change made since, on any device, is later


def log(state):
    return {"v": 1, "feeds": state.get("feeds", {}), "order": state.get("order", {"at": LONG_AGO, "ids": []})}


def rows(state):
    """The log's feeds, as store.feeds() gives them."""
    feeds = state.get("feeds", {})
    return [{"id": i, "url": feeds[i]["url"], "title": feeds[i]["title"]}
            for i in merge.weave(log(state)["order"]["ids"], sorted(feeds)) if i in feeds and feeds[i]["on"]]


def note(state, listed, now=None):
    """The log brought up to feeds.json's rows (store.feeds())."""
    now = now or time.time()
    first = "listed" not in state
    was = {fid: title for fid, title in state.get("listed", [])}
    feeds, order = state.setdefault("feeds", {}), log(state)["order"]
    ids = list(dict.fromkeys(f["id"] for f in listed))

    def when(seen=None):
        return LONG_AGO if first else merge.stamp(now, seen)
    for f in listed:
        rec = feeds.get(f["id"])
        if rec is None:
            feeds[f["id"]] = {"url": f["url"], "title": f["title"], "titled": when(), "on": True, "at": when()}
            continue
        if f["id"] not in was and not rec["on"]:
            rec.update(on=True, at=when(rec["at"]))
        if f["title"] != was.get(f["id"], rec["title"]):
            rec.update(title=f["title"], titled=when(rec["titled"]))
    for fid in set(was) - set(ids):
        if fid in feeds and feeds[fid]["on"]:
            feeds[fid].update(on=False, at=when(feeds[fid]["at"]))
    moved = [i for i in ids if i in was] != [i for i in was if i in ids]
    state["order"] = {"at": when(order["at"]) if moved else order["at"], "ids": merge.weave(ids, order["ids"])}
    state["listed"] = [[f["id"], f["title"]] for f in listed]


@contextlib.contextmanager
def changing():
    """feeds.json's rows, for the caller to change in place: written and noted after, under the store's lock. A lost
    file's come back from the log first, or adding one feed would leave it the only one. Yields the rows."""
    with store.locked():
        state = store.load(store.STATE, {})
        have, broken = store.read_feeds()
        if have is None:
            have = rows(state)
        note(state, have)
        yield have
        if broken:              # a hand edit gone wrong: the user's words, kept beside
            aside, n = store.FEEDS + ".broken", 1
            while os.path.exists(aside):
                n += 1
                aside = "%s.broken.%d" % (store.FEEDS, n)
            os.replace(store.FEEDS, aside)
        for f in have:
            f["id"] = store.feed_id(f["url"])
        store.save_feeds(have)
        note(state, have)
        store.save(store.STATE, state)
