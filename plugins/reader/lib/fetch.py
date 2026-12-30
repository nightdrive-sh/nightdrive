"""Fetching the feeds: each feed's new articles, their pictures, and for an article whose feed gives only an excerpt (or
no picture) its page, read once: the text is kept for reading offline and the page's picture used.

Feeds are fetched side by side; the network work happens outside the lock, and each feed's articles are merged in
under it, so marking articles read in the window meanwhile is never lost.
"""
import contextlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import article
import feedparse
import images
import net
import offline
import samepic
import store

WORKERS = 6             # feeds fetched at once
PAGES_PER_FEED = 10     # article pages read per feed and fetch, newest first (the first fetch of a feed has many)
FULL_WORDS = 150        # a feed's content with fewer words is an excerpt, and the page is read for the text
PLACEHOLDERS = 20       # a feed's site pictures (its logo as og:image) remembered, so a story alone gets none either
FEED_BUDGET = 120       # seconds a feed's pages and pictures may take: then its stories are kept as they are
_merge = threading.Lock()


def load_feed(url, etag="", modified="", local=False):
    """(parsed feed, headers). Raises net.NotModified, net.Error, feedparse.NotAFeed."""
    data, final, headers = net.get(url, etag=etag, modified=modified, local=local, pin=local,
                                   accept="application/rss+xml, application/atom+xml, application/xml, text/xml, */*")
    return feedparse.parse(data, final), headers


def save_content(iid, blocks, source):
    store.save(store.content_path(iid), {"blocks": blocks, "source": source})


def read_page(link, local=False):
    """The page's { blocks, image, … }; raises net.Error, also for a page that can't be read (article.py failing)."""
    data, final, headers = net.get(link, accept="text/html,*/*", local=local)
    try:
        return article.from_page(net.text(data, headers), final)
    except Exception as e:      # a page no reader expected: that story without its page, not the whole fetch gone
        raise net.Error("The page didn't read: %s" % (str(e) or type(e).__name__))


def raw_id(feed, raw):
    return store.item_id(feed["id"], raw["key"] or raw["link"] or raw["title"])


def new_article(feed, raw, now):
    iid = raw_id(feed, raw)
    rec = {"id": iid, "feed": feed["id"], "title": raw["title"] or "(untitled)", "link": raw["link"],
           "author": raw["author"], "published": raw["published"] or now, "summary": raw["summary"],
           "fetched": now, "image": None, "words": 0, "partial": True}
    if raw["content"]:
        blocks = article.from_html(raw["content"], raw["link"] or feed["url"], raw["title"])
        rec["words"] = article.words(blocks)
        if rec["words"] >= FULL_WORDS:
            save_content(iid, blocks, "feed")
            rec["partial"] = False
    return rec, raw["image"]


def fetch_feed(feed, fstate):
    """The feed's new articles merged into the store; returns its new state ({ etag, modified, error, … }).
    Whatever goes wrong in it is this feed's error: the other feeds are fetched and every feed's state saved."""
    st = dict(fstate)
    st["fetched"] = int(time.time())
    st["new"] = 0
    try:
        return _fetch_feed(feed, st)
    except Exception as e:
        st["error"] = "%s: %s" % (type(e).__name__, e)
        return st


def _fetch_feed(feed, st):
    # A feed on the local network (the user's own, a NAS's) may point there too; load_feed's pin makes sure its server
    # is there, not only its name. Its stories keep that ("local"), for their pages read when opened.
    local = net.is_local(feed["url"])
    try:
        parsed, headers = load_feed(feed["url"], st.get("etag", ""), st.get("modified", ""), local=local)
    except net.NotModified:
        st["error"] = ""
        return st
    except (net.Error, feedparse.NotAFeed) as e:
        st["error"] = str(e)
        st["down"] = isinstance(e, net.Unreachable)     # fetch_all's, not kept: every feed so is Reader offline
        return st
    st.update(error="", etag=headers.get("etag", ""), modified=headers.get("last-modified", ""),
              title=parsed["title"], site=parsed["site"])
    known = store.load(store.ITEMS, {})
    gone = store.load(store.STATE, {}).get("gone", {})
    now = int(time.time())
    # What prune would drop at once, or dropped already (store.prune's "gone": too many, or an undated story kept its
    # 45 days) is no new story: without this one still in the feed was new again, its page and pictures fetched again
    cutoff = now - store.KEEP_DAYS * 86400
    listed, cand = set(), []
    for raw in parsed["items"]:
        iid = raw_id(feed, raw)
        listed.add(iid)
        if iid not in known and iid not in gone and (raw["published"] or now) >= cutoff:
            cand.append((raw["published"] or now, iid, raw))
    cand.sort(key=lambda x: x[0], reverse=True)
    passed = [iid for _, iid, _ in cand[store.KEEP_PER_FEED:]]
    fresh = [new_article(feed, raw, now) for _, _, raw in cand[:store.KEEP_PER_FEED]]
    for rec, _ in fresh:
        rec["local"] = local
    until = time.monotonic() + FEED_BUDGET
    # Pages read, not stories passed: a feed whose newest stories have their pictures and text (IGN's) still has its
    # older ones' pages read, whose feed picture was only a thumbnail (160 × 90, images.MIN_SIDE) (#5646)
    pages = 0
    # A site's page names its logo as og:image where a story has no picture of its own (IGN's red pad): the same picture
    # for two stories of a fetch is that, not theirs, and is remembered in the feed's state (#5646)
    placeholders = set(st.get("placeholders", []))
    from_page = {}
    for rec, image_url in fresh:
        if time.monotonic() > until:        # a slow site: the rest without their pictures, their pages read when opened
            break
        if image_url:
            rec["image"] = images.fetch(image_url, referer=rec["link"], local=local)
        if (rec["partial"] or not rec["image"]) and rec["link"] and pages < PAGES_PER_FEED:
            pages += 1
            try:
                page = read_page(rec["link"], local=local)
            except net.Error:
                page = None
            if page:
                if not rec["image"] and page["image"] and page["image"] not in placeholders:
                    rec["image"] = images.fetch(page["image"], referer=rec["link"], local=local)
                    if rec["image"]:
                        from_page.setdefault(page["image"], []).append(rec)
                words = article.words(page["blocks"])
                if rec["partial"] and words > max(rec["words"], 60):
                    save_content(rec["id"], page["blocks"], "page")
                    rec["words"], rec["partial"] = words, False
    shared = [url for url, recs in from_page.items() if len(recs) > 1]
    for url in shared:
        for rec in from_page[url]:
            rec["image"] = None
    if shared:
        st["placeholders"] = (st.get("placeholders", []) + shared)[-PLACEHOLDERS:]
    with _merge, store.locked():
        # Removed while it was fetched (reader.py remove): its stories don't come back as orphans
        if not any(f["id"] == feed["id"] for f in store.feeds()):
            for rec, _ in fresh:
                with contextlib.suppress(OSError):
                    os.remove(store.content_path(rec["id"]))
            return st
        items = store.load(store.ITEMS, {})
        for rec, _ in fresh:
            items.setdefault(rec["id"], rec)
        state = store.load(store.STATE, {})
        g = state.setdefault("gone", {})
        g.update((iid, feed["id"]) for iid in passed)
        # Forgotten once the feed no longer lists it: the list stays as long as the feeds' own
        state["gone"] = {k: v for k, v in g.items() if v != feed["id"] or k in listed}
        store.save(store.ITEMS, store.prune(items, state))
        store.save(store.STATE, state)
    st["new"] = len(fresh)
    return st


def fetch_all(only=None):
    """Every feed (or the ids in only); returns { feed id: state }."""
    feeds = [f for f in store.feeds() if not only or f["id"] in only]
    states = store.load(store.FEED_STATE, {})
    with ThreadPoolExecutor(WORKERS) as pool:
        done = dict(zip([f["id"] for f in feeds], pool.map(lambda f: fetch_feed(f, states.get(f["id"], {})), feeds)))
    down = [st.pop("down", False) for st in done.values()]
    # Not one feed answered (no network, a flight): Reader is offline, and the feeds keep their states, so no error shows
    # on them; the window tries again every minute meanwhile (Store.qml), and the first fetch that reaches one is online
    # Only a fetch of them all tells: one feed's server gone (`reader add`, `fetch ID`) is that feed's error
    if not only and done and all(down):
        offline.set_offline(True)
        return done
    if not all(down):
        offline.set_offline(False)
    with _merge, store.locked():
        states = store.load(store.FEED_STATE, {})
        states.update(done)
        ids = {f["id"] for f in store.feeds()}
        store.save(store.FEED_STATE, {k: v for k, v in states.items() if k in ids})
    turn_webps()
    store.sweep()
    return done


def own_picture(it):
    """The picture of a story that came through the Hub (synced.py), which brings only its address: fetched once here."""
    if not it.get("picture") or it.get("image"):
        return
    try:
        got = images.fetch(it["picture"], referer=it.get("link", ""), strict=True)
    except net.Unreachable:
        return              # no network now: the next time
    except net.Error:
        got = None
    it["image"] = got
    set_image(it["id"], got)


def article_text(it):
    """{ blocks, partial } of an article, read from its page now if the fetch didn't keep its text, with its pictures."""
    own_picture(it)
    path = store.content_path(it["id"])
    # A saved story's copy in the data folder, which the backup has (offline.keep_saved), where the cache lost it
    data = store.load(path, None) or store.load(store.saved_path(it["id"]), None)
    local = bool(it.get("local"))       # its feed's server was on the local network (_fetch_feed)
    if data is None:
        data = {"blocks": [], "source": ""}
        if it.get("link"):
            try:
                page = read_page(it["link"], local=local)
                if article.words(page["blocks"]) > 40:
                    data = {"blocks": page["blocks"], "source": "page"}
                else:       # it opened, but nothing on it read as the article: say so, or the summary looks like it
                    data["error"] = "no article text on it"
            except net.Error as e:
                data["error"] = str(e)
                data["down"] = isinstance(e, net.Unreachable)
        if not data["blocks"] and it.get("summary"):
            data["blocks"] = [{"t": "p", "h": article.esc(it["summary"])}]
            data["partial"] = True
    changed = False
    if not data.get("imaged"):
        keep, missed = [], False
        for b in data["blocks"]:
            if b["t"] == "img" and "path" not in b:
                try:
                    got = images.fetch(b["src"], referer=it.get("link", ""), local=local, strict=True)
                except net.Unreachable:
                    # No network now: its place stays, to be fetched the next time (offline.py's next run, or opened)
                    keep.append(b)
                    missed = True
                    continue
                except net.Error:
                    got = None
                if not got:
                    continue
                b.update(path=got["path"], iw=got["w"], ih=got["h"])     # "h" is a text block's words
            keep.append(b)
        data["blocks"], data["imaged"] = keep, not missed
        changed = True
    for b in data["blocks"]:        # a text's WebPs, kept before they were turned (#5453)
        new = images.turned(b.get("path")) if b["t"] == "img" else None
        if new:
            b["path"], changed = new, True
    # Texts imaged before #5413 get it too, once; one with a picture still to come once it has come, as it may be the copy
    if not data.get("deduped") and data.get("imaged"):
        # The article's own picture again in its text, in any size, is the window's (shown above the headline), and the
        # bigger of the two becomes that one
        data["blocks"], better = samepic.drop_hero(data["blocks"], it.get("image"))
        data["deduped"] = changed = True
        if better:
            better["shade"] = images.shade_of(better["path"])
            it["image"] = better
            set_image(it["id"], better)
    if changed and data.get("source"):
        store.save(path, data)
    if data.get("down") is None:
        data["down"] = not data.get("imaged")   # a picture missed for want of a network
    return data


def turn_webps():
    """The stories' WebP pictures fetched before #5453, which Qt can't show, turned into JPEGs or PNGs once, and the
    shade of those fetched before #5651 read once: the decoding outside the lock, as it takes a moment each, then the
    new paths and shades in."""
    turned, shades = {}, {}
    for iid, it in store.load(store.ITEMS, {}).items():
        image = it.get("image") or {}
        new = images.turned(image.get("path"))
        if new:
            turned[iid] = new
        if image.get("path") and "shade" not in image:
            shades[iid] = images.shade_of(new or image["path"])
    if not turned and not shades:
        return
    with _merge, store.locked():
        items = store.load(store.ITEMS, {})
        for iid, new in turned.items():
            image = (items.get(iid) or {}).get("image")
            if image and image.get("path", "").endswith(".webp"):
                image["path"] = new
        for iid, sh in shades.items():
            image = (items.get(iid) or {}).get("image")
            if image and "shade" not in image:
                image["shade"] = sh
        store.save(store.ITEMS, items)


def set_image(iid, image):
    with _merge, store.locked():
        items = store.load(store.ITEMS, {})
        if iid in items:
            items[iid]["image"] = image
            items[iid].pop("picture", None)
            store.save(store.ITEMS, items)


if __name__ == "__main__":
    print(json.dumps(fetch_all(), indent=1))
