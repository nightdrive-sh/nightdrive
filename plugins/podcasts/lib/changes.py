"""What a person does with podcasts: subscribing, Up Next, how far an episode is, what plays. The window, the command
and Claude's tools all come through here, so they agree on what each does (#4819's picks). Each takes the lock."""
import time

import directory
import episodes
import fetch
import podfeed
import store


def preview(ref):
    """A podcast's feed by its address, its Apple address or number, or a subscription's name: (the feed's file, the
    directory's row or None). Read from here when it is subscribed to."""
    try:
        pid = episodes.find_podcast(ref)        # first: an id of digits alone looks like Apple's number
    except store.Error:
        found = directory.lookup(ref)
        if not found and "." not in ref and ":" not in ref:       # a name, not an address
            raise
        return fetch.load(found["feed"] if found else ref)[0], found
    doc = store.read("feeds/%s.json" % pid)
    return doc or fetch.load(store.read("subs/%s.json" % pid)["feed"])[0], None


def subscribe(ref):
    """The podcast's row, its episodes here at once; `new` False when it was subscribed to already. The feed is read
    first: an address that isn't a podcast's is said so now, not by the Hub later."""
    doc, found = preview(ref)
    pid = doc["id"]
    with store.locked():
        old = store.read("subs/%s.json" % pid)
        if not old:
            store.set_ended(remove=store.files_of(pid))
            if not store.read("feeds/%s.json" % pid):
                store.write_file(store.root() / ("feeds/%s.json" % pid), podfeed.dump(doc))
            store.write("subs/%s.json" % pid, {
                "v": 1, "id": pid, "feed": doc["feed"], "title": doc["title"], "author": doc["author"],
                "image": doc["image"] or (found or {}).get("image", ""), "added": int(time.time())})
        return {**episodes.podcast(pid), "new": not old}


def unsubscribe(ref):
    """What was heard and how far stays, and so do its episodes in Up Next: subscribing again goes on from there."""
    with store.locked():
        pid = episodes.find_podcast(ref)
        row = episodes.podcast(pid)
        store.set_ended(add=store.files_of(pid))
        store.remove("subs/%s.json" % pid)
        store.remove("feeds/%s.json" % pid)
    return row


# --- Up Next ---

def _snapshot(ref, feed=None):
    """feed: the address of a podcast not subscribed to, whose episode it is"""
    return episodes.find(ref, fetch.load(feed)[0] if feed else None)


def queue_add(ref, first=False, feed=None):
    snap = _snapshot(ref, feed)
    with store.locked():
        rest = [e for e in store.queue() if e["id"] != snap["id"]]
        store.set_queue([snap] + rest if first else rest + [snap])


def queue_remove(ref):
    with store.locked():
        snap = episodes.find(ref)
        store.set_queue([e for e in store.queue() if e["id"] != snap["id"]])


def queue_move(ref, to):
    """to: its new place, 1 the first."""
    with store.locked():
        snap, items = episodes.find(ref), store.queue()
        rest = [e for e in items if e["id"] != snap["id"]]
        if len(rest) == len(items):
            raise store.Error("%s isn't in Up Next" % snap["title"])
        rest.insert(max(0, to - 1), snap)
        store.set_queue(rest)


def queue_clear():
    with store.locked():
        store.set_queue([])


# --- Listening ---

def place(ref, seconds, secs=0, feed=None):
    snap = _snapshot(ref, feed)
    with store.locked():
        store.set_place(snap["id"], seconds, secs=secs)
    return snap["id"]


def played(ref, heard=True, feed=None):
    """Heard: out of Up Next, and no longer what plays. Not heard: from its beginning."""
    snap = _snapshot(ref, feed)
    with store.locked():
        store.set_place(snap["id"], 0, played=heard)
        if heard:
            store.set_queue([e for e in store.queue() if e["id"] != snap["id"]])
            if (store.now() or {}).get("id") == snap["id"]:
                store.set_now(None)
    return snap["id"]


def start(ref, feed=None):
    """ref plays now (the player calls this as it starts one): out of Up Next, and one half heard before it goes first
    there, unless it was only a listen to a podcast not subscribed to."""
    snap = _snapshot(ref, feed)
    with store.locked():
        was, items = store.now(), [e for e in store.queue() if e["id"] != snap["id"]]
        if was and was["id"] != snap["id"]:
            p = store.place(was["id"])
            if p["place"] > 0 and not p["played"] and was["id"].partition("/")[0] in store.ids("subs"):
                items = [was] + [e for e in items if e["id"] != was["id"]]
        store.set_queue(items)
        if store.place(snap["id"])["played"]:
            store.set_place(snap["id"], 0)
        store.set_now(snap)


def stop():
    """Nothing plays, and nothing waits to go on."""
    with store.locked():
        if store.now():
            store.set_now(None)
