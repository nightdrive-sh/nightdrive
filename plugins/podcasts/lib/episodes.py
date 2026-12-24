"""What Podcasts shows, put together from its files (store.py): the subscriptions, a podcast's episodes with how far
each is, the new ones, and an episode or a podcast found by what a person or a script calls it."""
import time

import known
import podfeed
import store

NEW_DAYS = 14           # New episodes goes this far back
PREFIX = 4              # characters of an id that are enough to name it, when no other begins so


def podcast(pid, doc=None, errors=None):
    """A podcast's row: its subscription's facts, or a feed's (doc) that isn't subscribed to."""
    sub = store.read("subs/%s.json" % pid)
    feed = doc or store.read("feeds/%s.json" % pid) or {}
    facts = {**(sub or {}), **{k: v for k, v in feed.items() if v}}
    err = (errors or {}).get(pid) if sub else None
    return {"id": pid, "title": facts.get("title") or "", "author": facts.get("author") or "",
            "about": feed.get("about") or "", "image": facts.get("image") or "", "link": feed.get("link") or "",
            "feed": facts.get("feed") or "", "subscribed": sub is not None, "added": (sub or {}).get("added") or 0,
            "episodes": len(feed.get("episodes") or []),
            "latest": max((e["published"] for e in feed.get("episodes") or []), default=0),
            "error": err.get("why", "") if isinstance(err, dict) else ""}


def subscriptions():
    errors = (store.read(store.merge.FETCHER) or {}).get("errors") or {}
    rows = [podcast(pid, errors=errors) for pid in store.ids("subs")]
    return sorted(rows, key=lambda p: (p["title"].casefold(), p["id"]))


def snapshot(pid, title, e, image=""):
    """An episode as Up Next and now.json keep it: shown and played without its feed, on any device."""
    return {"id": "%s/%s" % (pid, e["id"]), "podcast": title, "title": e["title"], "url": e["url"],
            "type": e.get("type") or "", "secs": e.get("secs") or 0, "published": e.get("published") or 0,
            "image": e.get("image") or image}


def with_place(snap, queued, about="", link=""):
    p = store.place(snap["id"])
    return {**snap, "secs": p.get("secs") or snap.get("secs") or 0, "about": about, "link": link,
            "place": p["place"], "played": p["played"], "queued": snap["id"] in queued,
            "at": p["at"], "by": p.get("by") or ""}


def of_podcast(pid, doc=None, since=0):
    """Its episodes, the newest first; since: only those published after it."""
    doc = doc or store.read("feeds/%s.json" % pid)
    if not doc:
        return []
    queued = {e["id"] for e in store.queue()}
    return [with_place(snapshot(pid, doc["title"], e, doc.get("image") or ""), queued, e.get("about") or "",
                       e.get("link") or "") for e in doc["episodes"] if e["published"] >= since]


def new(days=NEW_DAYS):
    """Every subscription's episodes of the last days that weren't heard, the newest first."""
    since = time.time() - days * 86400
    return sorted((e for pid in store.ids("subs") for e in of_podcast(pid, since=since) if not e["played"]),
                  key=lambda e: -e["published"])


def up_next():
    items = store.queue()
    queued = {e["id"] for e in items}
    return [with_place(e, queued) for e in items]


def playing():
    e = store.now()
    return with_place(e, {x["id"] for x in store.queue()}) if e else None


# --- Found by name ---

def _one(found, ref, what):
    if len(found) == 1:
        return found[0]
    if found:
        raise store.Error("%s is more than one %s: give more of it, or its id" % (ref, what))
    raise store.Error("No %s %s" % (what, ref))


def find_podcast(ref):
    """The id of a subscription: by its id or the beginning of it, its feed's address, or words of its title."""
    subs = {pid: store.read("subs/%s.json" % pid) for pid in store.ids("subs")}
    if ref in subs:
        return ref
    pid = podfeed.feed_id(ref) if podfeed.feed_url(ref) else ""
    if pid in subs:
        return pid
    found = [p for p in subs if len(ref) >= PREFIX and p.startswith(ref)]
    if not found:
        words = ref.casefold()
        titles = {p: d["title"].casefold() for p, d in subs.items() if d}
        found = [p for p, t in titles.items() if t == words] or [p for p, t in titles.items() if words and words in t]
    return _one(found, ref, "subscription")


def find(ref, doc=None):
    """An episode's snapshot by its id (<podcast>/<episode>), or the beginning of its own part as the lists print it:
    from the subscriptions, Up Next, what plays and (by its whole id) what was done to one before, or from doc, a feed not subscribed to."""
    found_in = {}
    docs = [doc] if doc else [d for d in (store.read("feeds/%s.json" % pid) for pid in store.ids("feeds")) if d]
    for d in docs:
        for e in d["episodes"]:
            found_in["%s/%s" % (d["id"], e["id"])] = (d, e)
    for e in [] if doc else store.queue() + [store.now()]:
        if e:
            found_in.setdefault(e["id"], (None, e))
    past = None if doc or ref in found_in else known.episode(ref)
    if past:
        return past
    found = [ref] if ref in found_in else [i for i in found_in
                                        if len(ref) >= PREFIX and (i.startswith(ref) or i.partition("/")[2].startswith(ref))]
    d, e = found_in[_one(found, ref, "episode")]
    return snapshot(d["id"], d["title"], e, d.get("image") or "") if d else e
