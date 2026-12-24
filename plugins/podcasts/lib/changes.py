"""What a person does with podcasts: subscribing, Up Next, how far an episode is, what plays. The window, the command
and Claude's tools all come through here, so they agree on what each does (#4819's picks). Each takes the lock."""
import time

import directory
import episodes
import fetch
import known
import media
import podfeed
import store

LOOK = 3600         # s a feed looked at without subscribing answers for its episodes, before it is fetched again
KEEP = 7 * 86400    # s it is kept for its page, which may stay open


def _look(pid):
    return media.cache() / "looks" / (pid + ".json")


def looked(pid, within=LOOK):
    """The feed of a podcast looked at within the hour (preview), or None: what is done to its episodes, and the window
    drawing its page again, needn't fetch it each time."""
    try:
        if time.time() - _look(pid).stat().st_mtime < within:
            return store.merge.parse("feeds/%s.json" % pid, _look(pid).read_bytes())
    except OSError:
        pass
    return None


def _keep_look(doc):
    store.write_file(_look(doc["id"]), podfeed.dump(doc))
    for f in _look(doc["id"]).parent.iterdir():
        try:
            if time.time() - f.stat().st_mtime > KEEP:
                f.unlink(missing_ok=True)
        except FileNotFoundError:       # another look's, renamed into its place meanwhile (suggest.py reads several at once)
            pass


def preview(ref):
    """A podcast's feed by its address, its Apple address or number, or a subscription's name: (the feed's file, the
    directory's row or None). Read from here when it is subscribed to."""
    try:
        pid = episodes.find_podcast(ref)        # first: an id of digits alone looks like Apple's number
    except store.Error:
        found = directory.lookup(ref)
        if not found and "." not in ref and ":" not in ref:       # a name, not an address
            raise
        address = found["feed"] if found else ref
        try:
            doc = fetch.load(address)[0]
        except store.Error:
            # Undo of an unsubscribing gives the address: offline, or with the feed gone, as it was kept then
            doc = looked(podfeed.feed_id(address), KEEP)
            if not doc:
                raise
            return doc, found
        _keep_look({**doc, "image": doc["image"] or (found or {}).get("image", "")})
        return doc, found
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
        row, doc = episodes.podcast(pid), store.read("feeds/%s.json" % pid)
        store.set_ended(add=store.files_of(pid))
        store.remove("subs/%s.json" % pid)
        store.remove("feeds/%s.json" % pid)
        known.keep_episodes(store.queue() + [store.now()])
    # Its page may be open: it goes on showing, and can subscribe again
    if doc:
        _keep_look(doc)
    known.keep_feed(pid, row["feed"], known.is_local(pid))
    return row


# --- Up Next ---

def _snapshot(ref, feed=None):
    """feed: the address of a podcast not subscribed to, whose episode it is"""
    pid = podfeed.feed_id(podfeed.feed_url(feed) or feed) if feed else ref.partition("/")[0]
    look, snap = None if pid in store.ids("subs") else looked(pid), None
    # The look first: an address in Up Next, or remembered, may have moved since
    for doc in [look, None] if look else [None]:
        try:
            snap = episodes.find(ref, doc)
        except store.Error:
            continue
        if doc or not feed or snap["id"] == ref:        # a beginning of an id is that podcast's first
            break
        snap = None
    if not snap and feed:
        doc = fetch.load(feed)[0]
        _keep_look(doc)
        snap = episodes.find(ref, doc)
    elif not snap:
        snap = episodes.find(ref)       # says what is wrong
    if snap["id"].partition("/")[0] not in store.ids("subs"):
        with store.locked():
            known.keep_episodes([snap])
    return snap


def queue_add(ref, first=False, feed=None, at=None):
    """at: its place, 1 the first (an undo puts one back where it was)"""
    snap = _snapshot(ref, feed)
    with store.locked():
        rest = [e for e in store.queue() if e["id"] != snap["id"]]
        rest.insert(0 if first else len(rest) if at is None else max(0, at - 1), snap)
        store.set_queue(rest)


def queue_remove(ref):
    snap = _snapshot(ref)
    with store.locked():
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


def unstart(ref, was="", at=0, heard=False):
    """Takes back a start (Claude's podcasts_play): `was` is what plays again ("": nothing), ref back in Up Next at `at`
    (1 the first, 0: it wasn't there), and heard as before."""
    snap = _snapshot(ref)
    before = _snapshot(was) if was else None
    with store.locked():
        if (store.now() or {}).get("id") != snap["id"]:
            raise store.Error("Something else plays now, so there is nothing to take back")
        items = [e for e in store.queue() if e["id"] not in (snap["id"], was)]
        if at:
            items.insert(at - 1, snap)
        store.set_queue(items)
        if heard:
            store.set_place(snap["id"], 0, played=True)
        store.set_now(before)


def stop():
    """Nothing plays, and nothing waits to go on."""
    with store.locked():
        if store.now():
            store.set_now(None)
