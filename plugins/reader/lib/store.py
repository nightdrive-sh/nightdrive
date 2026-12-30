"""Reader's files: the feeds (config), the articles and what was read or saved (data), images and articles (cache).

Every write goes through a temporary file and a rename, under one lock, so the fetch running in the background and a
click in the window (marking an article read) never lose each other's change.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import time

import marks

HOME = os.path.expanduser("~")
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or HOME + "/.config", "reader")
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or HOME + "/.local/share", "reader")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or HOME + "/.cache", "reader")

FEEDS = os.path.join(CONFIG_DIR, "feeds.json")      # [{ url, title }]: the user's, by hand too
ITEMS = os.path.join(DATA_DIR, "items.json")        # { id: article without its text }
# { read: {id: t}, saved: {id: t}, later: {id: t}, opens: {feed: n}, gone: {id: feed} }, and when each changed: marks.py, feedlog.py
STATE = os.path.join(DATA_DIR, "state.json")
FEED_STATE = os.path.join(DATA_DIR, "feeds-state.json")  # { feed id: { etag, modified, fetched, error, site } }
# An article's text as blocks, one file each (article.py): in the cache with its pictures, as the backup leaves the cache
# out and offline.py holds both to the user's limit (#5580); before that in the data folder (OLD_CONTENT, moved once)
CONTENT_DIR = os.path.join(CACHE_DIR, "content")
OLD_CONTENT = os.path.join(DATA_DIR, "content")
SAVED_CONTENT = os.path.join(DATA_DIR, "saved")     # a saved story's text copied here too, for the backup (offline.py)
IMAGE_DIR = os.path.join(CACHE_DIR, "images")
LOCK = os.path.join(DATA_DIR, ".lock")
SWEPT = os.path.join(DATA_DIR, ".swept")             # when sweep last went through the cache

KEEP_DAYS = 45          # older articles go, unless saved or in Read later
KEEP_PER_FEED = 300     # and a feed keeps at most this many
SWEEP_EVERY = 86400     # seconds between two sweeps of the pictures and texts no story has any more
SPARE = 86400           # and one younger than this stays: a fetch running meanwhile keeps its own before it merges


def feed_id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:10]


def item_id(feed, key):
    return hashlib.sha1((feed + "\n" + key).encode()).hexdigest()[:16]


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


@contextlib.contextmanager
def locked():
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LOCK, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_feeds():
    """(feeds.json's rows, False); (None, broken) without one: lost or empty, or broken, something in it that doesn't read."""
    try:
        with open(FEEDS, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return None, False
    except (OSError, ValueError):
        return None, True
    try:
        rows = json.loads(text)["feeds"]
        rows = [{"url": f} if isinstance(f, str) else f for f in rows]
        return [{"id": feed_id(f["url"]), "url": f["url"], "title": str(f.get("title") or "")} for f in rows if f.get("url")], False
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, bool(text.strip())


def feeds():
    return read_feeds()[0] or []


def save_feeds(rows):
    save(FEEDS, {"feeds": [{"url": f["url"], "title": f.get("title", "")} for f in rows]})


_moved = False


def content_path(iid):
    moved()
    return os.path.join(CONTENT_DIR, iid + ".json")


def saved_path(iid):
    return os.path.join(SAVED_CONTENT, iid + ".json")


def moved():
    """The old texts moved in, the first time a process asks for one (move_old_content)."""
    global _moved
    if not _moved:
        _moved = True
        move_old_content()


def move_old_content():
    """The texts kept in the data folder before #5580 into the cache, once: a rename on the same disk, else a copy.
    Two processes at it at once each move what the other hasn't."""
    try:
        names = os.listdir(OLD_CONTENT)
    except OSError:
        return
    os.makedirs(CONTENT_DIR, exist_ok=True)
    for name in names:
        src, dst = os.path.join(OLD_CONTENT, name), os.path.join(CONTENT_DIR, name)
        with contextlib.suppress(OSError):
            if os.path.exists(dst):         # fetched again, or moved by another process: whole, as written by a rename
                os.remove(src)
                continue
            try:
                os.rename(src, dst)
            except OSError:                 # another disk: copied under a hidden name first, then renamed
                tmp = dst + ".tmp%d" % os.getpid()
                shutil.copy2(src, tmp)
                os.replace(tmp, dst)
                os.remove(src)
    with contextlib.suppress(OSError):
        os.rmdir(OLD_CONTENT)


RELEASE_KEEP = 3600     # a story Claude took out of Saved or Read later stays this long, for its Undo (#5548)


def prune(items, state):
    """Drops what is too old or too many, unless saved or in Read later (or taken out of them by Claude within the
    hour its Undo lasts), with its text. Its read mark is kept a while longer (marks.tidy)."""
    now = time.time()
    state["released"] = {k: v for k, v in state.get("released", {}).items() if now - v < RELEASE_KEEP}
    kept = set(state.get("saved", {})) | set(state.get("later", {})) | set(state["released"])
    cutoff = time.time() - KEEP_DAYS * 86400
    by_feed = {}
    for iid, it in items.items():
        by_feed.setdefault(it["feed"], []).append(it)
    keep = {}
    for rows in by_feed.values():
        rows.sort(key=lambda x: x.get("published", 0), reverse=True)
        for n, it in enumerate(rows):
            if it["id"] in kept or (n < KEEP_PER_FEED and it.get("published", 0) >= cutoff):
                keep[it["id"]] = it
    gone = state.setdefault("gone", {})     # { id: feed }: fetch.py doesn't take them as new while the feed lists them
    for iid in set(items) - set(keep):
        gone[iid] = items[iid]["feed"]
        with contextlib.suppress(OSError):
            os.remove(content_path(iid))
    marks.tidy(state, keep, now)
    return keep


def drop_feeds(ids, items, state):
    """Feeds removed, here or on another device: their stories go with their texts, except saved ones and Read later's
    (prune removes only the texts of what it drops itself), and what was kept of the feeds. Returns the items left; the
    caller holds the lock, and saves them and the state."""
    kept = set(state.get("saved", {})) | set(state.get("later", {}))
    for iid, it in items.items():
        if it["feed"] in ids and iid not in kept:
            _remove(content_path(iid))
    items = {k: v for k, v in items.items() if v["feed"] not in ids or k in kept}
    items = prune(items, state)
    state["opens"] = {k: v for k, v in state.get("opens", {}).items() if k not in ids}
    state["gone"] = {k: v for k, v in state.get("gone", {}).items() if v not in ids}
    # Its etag goes too: added again (Claude's undo, #5548), the server would answer "not modified" to it, and the
    # stories dropped above wouldn't come back until the feed posts something new
    save(FEED_STATE, {k: v for k, v in load(FEED_STATE, {}).items() if k not in ids})
    return items


def sweep(now=None):
    """The pictures and texts no story has any more go, once a day: prune drops a story's text with it, but its pictures
    and the texts of stories that never got in (a feed removed meanwhile) stayed in the cache for good."""
    now = now or time.time()
    last = load(SWEPT, 0)
    if isinstance(last, (int, float)) and 0 <= now - last < SWEEP_EVERY:
        return
    moved()
    with locked():
        items = load(ITEMS, {})
        used = {(it.get("image") or {}).get("path") for it in items.values()}
        for path, age in _files(CONTENT_DIR, now):
            iid = os.path.basename(path)[:-len(".json")]
            if iid in items:
                used.update(b.get("path") for b in load(path, {}).get("blocks", []) if b.get("t") == "img")
            elif age > SPARE:       # a story gone, or a write cut off (its .tmp)
                _remove(path)
        # A text kept before #5453 may still name a WebP turned for another story since: its JPEG or PNG is the one used
        used.update(p[:-len(".webp")] + ext for p in list(used) if p and p.endswith(".webp") for ext in (".jpg", ".png"))
        for path, age in _files(IMAGE_DIR, now):
            # A ".none" marks a picture not worth fetching again; past KEEP_DAYS no story that had it is fetched again
            if path not in used and age > (KEEP_DAYS * 86400 if path.endswith(".none") else SPARE):
                _remove(path)
        save(SWEPT, now)


def _files(d, now):
    try:
        names = os.listdir(d)
    except OSError:
        return
    for name in names:
        p = os.path.join(d, name)
        try:
            yield p, now - os.path.getmtime(p)
        except OSError:
            pass


def _remove(path):
    with contextlib.suppress(OSError):
        os.remove(path)
