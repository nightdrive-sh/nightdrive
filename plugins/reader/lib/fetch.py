"""Fetching the feeds: each feed's new articles, their pictures, and for an article whose feed gives only an excerpt (or
no picture) its page, read once: the text is kept for reading offline and the page's picture used.

Feeds are fetched side by side; the network work happens outside the lock, and each feed's articles are merged in
under it, so marking articles read in the window meanwhile is never lost.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import article
import feedparse
import images
import net
import store

WORKERS = 6             # feeds fetched at once
PAGES_PER_FEED = 10     # article pages read per feed and fetch, newest first (the first fetch of a feed has many)
FULL_WORDS = 150        # a feed's content with fewer words is an excerpt, and the page is read for the text
_merge = threading.Lock()


def load_feed(url, etag="", modified=""):
    """(parsed feed, headers). Raises net.NotModified, net.Error, feedparse.NotAFeed."""
    data, final, headers = net.get(url, etag=etag, modified=modified,
                                   accept="application/rss+xml, application/atom+xml, application/xml, text/xml, */*")
    return feedparse.parse(data, final), headers


def save_content(iid, blocks, source):
    store.save(store.content_path(iid), {"blocks": blocks, "source": source})


def read_page(link):
    data, final, headers = net.get(link, accept="text/html,*/*")
    return article.from_page(net.text(data, headers), final)


def new_article(feed, raw, now):
    iid = store.item_id(feed["id"], raw["key"] or raw["link"] or raw["title"])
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
    """The feed's new articles merged into the store; returns its new state ({ etag, modified, error, … })."""
    st = dict(fstate)
    st["fetched"] = int(time.time())
    st["new"] = 0
    try:
        parsed, headers = load_feed(feed["url"], st.get("etag", ""), st.get("modified", ""))
    except net.NotModified:
        st["error"] = ""
        return st
    except (net.Error, feedparse.NotAFeed) as e:
        st["error"] = str(e)
        return st
    st.update(error="", etag=headers.get("etag", ""), modified=headers.get("last-modified", ""),
              title=parsed["title"], site=parsed["site"])
    known = store.load(store.ITEMS, {})
    now = int(time.time())
    fresh = []
    for raw in parsed["items"]:
        rec, image_url = new_article(feed, raw, now)
        if rec["id"] not in known:
            fresh.append((rec, image_url))
    fresh.sort(key=lambda x: x[0]["published"], reverse=True)
    for n, (rec, image_url) in enumerate(fresh):
        if image_url:
            rec["image"] = images.fetch(image_url, referer=rec["link"])
        if (rec["partial"] or not rec["image"]) and rec["link"] and n < PAGES_PER_FEED:
            try:
                page = read_page(rec["link"])
            except net.Error:
                page = None
            if page:
                if not rec["image"] and page["image"]:
                    rec["image"] = images.fetch(page["image"], referer=rec["link"])
                words = article.words(page["blocks"])
                if rec["partial"] and words > max(rec["words"], 60):
                    save_content(rec["id"], page["blocks"], "page")
                    rec["words"], rec["partial"] = words, False
    with _merge, store.locked():
        items = store.load(store.ITEMS, {})
        for rec, _ in fresh:
            items.setdefault(rec["id"], rec)
        state = store.load(store.STATE, {})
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
    with _merge, store.locked():
        states = store.load(store.FEED_STATE, {})
        states.update(done)
        ids = {f["id"] for f in store.feeds()}
        store.save(store.FEED_STATE, {k: v for k, v in states.items() if k in ids})
    return done


def article_text(it):
    """{ blocks, partial } of an article, read from its page now if the fetch didn't keep its text, with its pictures."""
    path = store.content_path(it["id"])
    data = store.load(path, None)
    if data is None:
        data = {"blocks": [], "source": ""}
        if it.get("link"):
            try:
                page = read_page(it["link"])
                if article.words(page["blocks"]) > 40:
                    data = {"blocks": page["blocks"], "source": "page"}
            except net.Error as e:
                data["error"] = str(e)
        if not data["blocks"] and it.get("summary"):
            data["blocks"] = [{"t": "p", "h": article.esc(it["summary"])}]
            data["partial"] = True
    if not data.get("imaged"):
        keep = []
        for b in data["blocks"]:
            if b["t"] == "img" and "path" not in b:
                got = images.fetch(b["src"], referer=it.get("link", ""))
                if not got:
                    continue
                b.update(path=got["path"], iw=got["w"], ih=got["h"])     # "h" is a text block's words
            keep.append(b)
        # The article's own picture again at its top is the window's (the page shows it above the headline)
        hero = (it.get("image") or {}).get("path")
        if keep and keep[0]["t"] == "img" and hero and keep[0].get("path") == hero:
            keep = keep[1:]
        data["blocks"], data["imaged"] = keep, True
        if data.get("source"):
            store.save(path, data)
    return data


if __name__ == "__main__":
    print(json.dumps(fetch_all(), indent=1))
