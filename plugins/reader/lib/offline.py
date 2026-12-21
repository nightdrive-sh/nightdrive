"""Reader without a network (#5580): every new story's text and pictures made ready in the cache once the feeds are
fetched, so the list, the stories and their pictures read on a flight; the cache held to the user's limit; and whether
the last fetch reached no feed at all (Reader offline: the window says so and tries again every minute).

  run()      the stories not yet ready made so, newest first, a few side by side (fetch.article_text, as opening one
             does), then trim(). After the feeds' fetch, in a process of its own (`reader.py offline`), so the list
             shows the new stories before their pages and pictures come.
  trim()     the oldest stories' texts and pictures go first: past the days kept, then past the megabytes. Saved
             stories and those in Read later always stay, their texts copied into the data folder too, for the backup. A story trimmed stays in the list; opened with a network
             its page is read as before.

The limit is "offlineDays" and "offlineMB" in ~/.config/reader/settings.json (the Feeds page sets them).
"""
import contextlib
import fcntl
import os
import time
from concurrent.futures import ThreadPoolExecutor

import store

WORKERS = 4             # stories made ready at once: a page and its pictures each, so a site gets a few requests at most
PER_RUN = 300           # and at most this many a run: the first run after an update has the whole backlog
TRIES = 3               # a story whose page doesn't read (and wasn't for want of a network) is tried this many runs
DAYS, MB = 30, 1000     # the limit when the settings name none
SETTINGS = os.path.join(store.CONFIG_DIR, "settings.json")
OFFLINE = os.path.join(store.DATA_DIR, "offline.json")      # { since: t } while the last fetch reached no feed
KEPT = os.path.join(store.CACHE_DIR, "offline.json")        # { trimmed: { id: t }, tried: { id: n } }
RUN_LOCK = os.path.join(store.CACHE_DIR, ".offline-lock")   # one run at a time (the window's, the Companion's)


def limits():
    """(days, megabytes) the cache keeps; a value that isn't a positive number is the default."""
    s = store.load(SETTINGS, {})
    s = s if isinstance(s, dict) else {}

    def pos(v, default):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else default
    return pos(s.get("offlineDays"), DAYS), pos(s.get("offlineMB"), MB)


def since():
    """When Reader went offline (the fetch that first reached no feed), 0 while online."""
    v = store.load(OFFLINE, {})
    return v.get("since", 0) if isinstance(v, dict) else 0


def set_offline(on):
    if on and not since():
        store.save(OFFLINE, {"since": int(time.time())})
    elif not on:
        with contextlib.suppress(OSError):
            os.remove(OFFLINE)


def ready(iid):
    """Whether the story reads offline: its text kept with its pictures (fetch.article_text's imaged)."""
    data = store.load(store.content_path(iid), None)
    return bool(data and data.get("source") and data.get("imaged"))


def run(now=None):
    """{ ready, failed, trimmed, busy }: the stories made ready this run, those that weren't, the ones trimmed."""
    os.makedirs(store.CACHE_DIR, exist_ok=True)
    with open(RUN_LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {"ready": 0, "failed": 0, "trimmed": 0, "busy": True}
        got = prefetch(now) if not since() else {"ready": 0, "failed": 0}
        got["trimmed"] = trim(now)
        return got


def prefetch(now=None):
    import fetch            # here: fetch imports this module for set_offline
    now = now or time.time()
    days, _ = limits()
    items = store.load(store.ITEMS, {})
    state = store.load(store.STATE, {})
    always = set(state.get("saved", {})) | set(state.get("later", {}))
    kept = store.load(KEPT, {})
    trimmed, tried = kept.get("trimmed", {}), kept.get("tried", {})
    cut = now - days * 86400
    todo = [it for it in items.values()
            if (it.get("published", 0) >= cut or it["id"] in always) and it["id"] not in trimmed
            and tried.get(it["id"], 0) < TRIES and not ready(it["id"])]
    todo.sort(key=lambda it: it.get("published", 0), reverse=True)

    def one(it):
        try:
            data = fetch.article_text(it)
        except Exception:       # a page no one expected: this story isn't ready, the others go on
            return it["id"], False, False
        return it["id"], bool(data.get("source") and data.get("imaged")), bool(data.get("down"))

    with ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(one, todo[:PER_RUN]))
    failed = 0
    for iid, ok, down in done:
        if not ok:
            failed += 1
            if not down:        # the network gone meanwhile isn't the page's fault
                tried[iid] = tried.get(iid, 0) + 1
    with store.locked():        # trim writes it too, from another process
        kept = store.load(KEPT, {})
        kept["tried"] = {k: v for k, v in {**kept.get("tried", {}), **tried}.items() if k in items}
        store.save(KEPT, kept)
    return {"ready": len(done) - failed, "failed": failed}


def _size(path):
    try:
        return os.path.getsize(path)
    except (OSError, TypeError):
        return 0


def trim(now=None):
    """The offline copies past the limit removed, the oldest first; how many stories lost theirs."""
    now = now or time.time()
    days, mb = limits()
    budget = mb * 1024 * 1024
    cut = now - days * 86400
    with store.locked():
        items = store.load(store.ITEMS, {})
        state = store.load(store.STATE, {})
        always = set(state.get("saved", {})) | set(state.get("later", {})) | set(state.get("released", {}))
        kept = store.load(KEPT, {})
        trimmed = {k: v for k, v in kept.get("trimmed", {}).items() if k in items}

        def files(it):
            text = store.content_path(it["id"])
            pics = {(it.get("image") or {}).get("path")}
            pics.update(b.get("path") for b in store.load(text, {}).get("blocks", []) if b.get("t") == "img")
            return text, {p for p in pics if p}

        # The saved ones first, as they stay whatever they take; then the newest down, until the limit
        rows = sorted(items.values(), key=lambda it: (it["id"] not in always, -it.get("published", 0)))
        used, counted, keep_pics, drop = 0, set(), set(), []
        for it in rows:
            text, pics = files(it)
            if not os.path.exists(text) and not any(os.path.exists(p) for p in pics):
                continue
            size = _size(text) + sum(_size(p) for p in pics - counted)
            if it["id"] in always or (it.get("published", 0) >= cut and used + size <= budget):
                used += size
                counted |= pics
                keep_pics |= pics
            else:
                drop.append((it["id"], text, pics))
        for iid, text, pics in drop:
            with contextlib.suppress(OSError):
                os.remove(text)
            for p in pics - keep_pics:
                with contextlib.suppress(OSError):
                    os.remove(p)
            trimmed[iid] = int(now)
        kept["trimmed"] = trimmed
        store.save(KEPT, kept)
        keep_saved(set(state.get("saved", {})) | set(state.get("later", {})))
    return len(drop)


def keep_saved(ids):
    """The texts of the saved stories and Read later's copied into the data folder too (store.SAVED_CONTENT), which
    the backup has and the cache isn't: a story whose page is gone still reads after a restore. Pictures stay in the
    cache. A copy goes once its story is no longer saved."""
    for iid in ids:
        src, dst = store.content_path(iid), store.saved_path(iid)
        try:
            if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
                continue
            data = store.load(src, None)
        except OSError:         # no text in the cache (not fetched, or lost): the copy there stays
            continue
        if data:
            store.save(dst, data)
    with contextlib.suppress(OSError):
        for name in os.listdir(store.SAVED_CONTENT):
            if name.endswith(".json") and name[:-5] not in ids:
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(store.SAVED_CONTENT, name))
