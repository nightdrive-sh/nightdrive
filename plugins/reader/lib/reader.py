#!/usr/bin/env python3
"""Reader's commands, for bin/reader and the window (app/Store.qml): JSON out where the window reads it.

  add URL           a feed, or a site's page (its feed is found); fetches it at once
  remove ID|URL     a feed and its articles (saved ones and those in Read later stay)
  rename ID|URL NAME   the feed's name in the window ("" for its own, tidied as when added)
  feeds [--json]    the feeds, one a line: id, address, name
  fetch [--feeds] [ID…]   new articles of every feed (or these), then their texts and pictures kept for reading
                    offline (offline.py; --feeds: not, the window runs `offline` after, as the list shows first)
  offline           the stories' texts and pictures kept for reading offline, the cache held to its limit (JSON)
  view              feeds and articles as the window shows them (JSON)
  article ID        an article's text as blocks (JSON); read from its page if the fetch didn't keep it
  seen ID… | unseen ID… | seen-feed ID|all | opened ID | save ID | unsave ID
  later ID… | unlater ID…   into Read later, or out of it
  saved [--json] | read-later [--json]   the saved articles, or Read later's (newest first)
  import FILE.opml | export
  library           the books and magazines in the library's folder (JSON; books.py)
  chapter ID N      an EPUB's part N as blocks (JSON)
  pages ID HEIGHT N…  a PDF's pages rendered at HEIGHT pixels (JSON: their files)
  position ID JSON PROGRESS   where a book was left
  add-books PATH…   EPUBs and PDFs (a folder's too) copied into the library (JSON; addbooks.py)
  items, text, add-new, remove-feed, restore, put, story   Claude's tools' (JSON; claude.py)
"""
import contextlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse
from xml.sax.saxutils import quoteattr

import feedname
import feedparse
import fetch
import net
import offline
import rank
import store

VIEW_PER_FEED = 150     # the window gets a feed's newest this many (and every saved one)


def out(x):
    json.dump(x, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


def find_feed(url):
    """(feed url, parsed feed) for what was pasted: a feed's address, or a page that names its feed."""
    url = url.strip()
    if url.startswith("feed://"):
        url = url[7:]
    tried = []
    # Without a scheme, https first, then http (a small site, a feed on the local network)
    for u in [url] if "://" in url else ["https://" + url, "http://" + url]:
        # An address the user gave on the local network is theirs to read; a public one may not lead in (net.py)
        local = net.is_local(u)
        try:
            data, final, headers = net.get(u, local=local, pin=local)
            break
        except net.Error as e:
            err = e
    else:
        raise SystemExit("Couldn't open %s: %s" % (url, err))
    try:
        return final, feedparse.parse(data, final)
    except feedparse.NotAFeed:
        pass
    found = feedparse.discover(net.text(data, headers), final)
    root = "{0.scheme}://{0.netloc}".format(urlparse(final))
    for cand in found + [root + g for g in feedparse.GUESSES]:
        if cand in tried:
            continue
        tried.append(cand)
        try:
            # A feed a local page names may be there too; one a public page names may not
            return cand, fetch.load_feed(cand, local=local and net.is_local(cand))[0]
        except (net.Error, net.NotModified, feedparse.NotAFeed):
            continue
    raise SystemExit("No feed found at %s" % url)


def add(url, found=None):
    feed_url, parsed = found or find_feed(url)
    feeds = store.feeds()
    fid = store.feed_id(feed_url)
    # The feed's own title without its "- All Stories" or tagline (feedname.py); one already there keeps its name
    have = next((f for f in feeds if f["id"] == fid), None)
    states = store.load(store.FEED_STATE, {})
    taken = [shown_name(f, states.get(f["id"], {})) for f in feeds]
    title = have["title"] if have else feedname.name_for(parsed["title"], taken)
    if not have:
        feeds.append({"url": feed_url, "title": title})
        store.save_feeds(feeds)
    state = fetch.fetch_all({fid}).get(fid, {})
    out({"id": fid, "url": feed_url, "title": title, "new": state.get("new", 0), "error": state.get("error", "")})


def remove(which):
    feeds = store.feeds()
    gone = [f for f in feeds if which in (f["id"], f["url"])]
    if not gone:
        raise SystemExit("No such feed: " + which)
    store.save_feeds([f for f in feeds if f not in gone])
    ids = {f["id"] for f in gone}
    with store.locked():
        items = store.load(store.ITEMS, {})
        state = store.load(store.STATE, {})
        saved = set(state.get("saved", {})) | set(state.get("later", {}))
        # The feed's stories go with their text (prune removes only what it drops itself); saved ones stay, and Read later's
        for k, v in items.items():
            if v["feed"] in ids and k not in saved:
                with contextlib.suppress(OSError):
                    os.remove(store.content_path(k))
        items = {k: v for k, v in items.items() if v["feed"] not in ids or k in saved}
        store.save(store.ITEMS, store.prune(items, state))
        state["opens"] = {k: v for k, v in state.get("opens", {}).items() if k not in ids}
        state["gone"] = {k: v for k, v in state.get("gone", {}).items() if v not in ids}
        store.save(store.STATE, state)
        # Its etag goes too: added again (Claude's undo, #5548), the server would answer "not modified" to it, and the
        # stories dropped above wouldn't come back until the feed posts something new
        states = store.load(store.FEED_STATE, {})
        store.save(store.FEED_STATE, {k: v for k, v in states.items() if k not in ids})
    print("Removed " + ", ".join(f["title"] or f["url"] for f in gone))


def rename(which, title):
    """The name the window shows for a feed; "" stores none, and the feed's own title shows, tidied (shown_name)."""
    feeds = store.feeds()
    hit = [f for f in feeds if which in (f["id"], f["url"])]
    if not hit:
        raise SystemExit("No such feed: " + which)
    for f in hit:
        f["title"] = " ".join(title.split())
    store.save_feeds(feeds)
    own = store.load(store.FEED_STATE, {})
    print("Renamed: " + shown_name(hit[0], own.get(hit[0]["id"], {})))


def shown_name(f, st):
    """The feed's name: the user's (or the one it got when added), else its own title tidied, else its site."""
    return f["title"] or feedname.tidy(st.get("title", "")) or urlparse(f["url"]).netloc


def list_feeds(as_json):
    states = store.load(store.FEED_STATE, {})
    rows = [{"id": f["id"], "url": f["url"], "name": shown_name(f, states.get(f["id"], {})),
             "own": states.get(f["id"], {}).get("title", ""), "error": states.get(f["id"], {}).get("error", "")}
            for f in store.feeds()]
    if as_json:
        # How many stories each has and how many unread, and its newest's time (Claude's reader_feeds, #5548)
        items = store.load(store.ITEMS, {})
        read = store.load(store.STATE, {}).get("read", {})
        for r in rows:
            mine = [x for x in items.values() if x["feed"] == r["id"]]
            r.update(count=len(mine), unread=sum(1 for x in mine if x["id"] not in read),
                     newest=when(max((x.get("published", 0) for x in mine), default=0)),
                     fetched=when(states.get(r["id"], {}).get("fetched", 0)))
        out(rows)
        return
    for r in rows:
        print("%s  %s  %s" % (r["id"], r["url"], r["name"]))


def when(t):
    """A time for a reader of JSON (Claude): local ISO 8601, "" for none."""
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t)) if t else ""


def view():
    feeds = store.feeds()
    states = store.load(store.FEED_STATE, {})
    items = store.load(store.ITEMS, {})
    state = store.load(store.STATE, {})
    read, saved, opens = state.get("read", {}), state.get("saved", {}), state.get("opens", {})
    later = state.get("later", {})
    kept = set(saved) | set(later)
    scores = rank.score_all(items, read, opens)
    by_feed = {}
    for it in items.values():
        by_feed.setdefault(it["feed"], []).append(it)
    rows = []
    feed_rows = []
    for f in feeds:
        st = states.get(f["id"], {})
        mine = sorted(by_feed.get(f["id"], []), key=lambda x: x["published"], reverse=True)
        feed_rows.append({"id": f["id"], "url": f["url"], "title": shown_name(f, st),
                          "site": st.get("site", ""), "error": st.get("error", ""), "fetched": st.get("fetched", 0),
                          "unread": sum(1 for x in mine if x["id"] not in read), "count": len(mine),
                          "newest": mine[0]["published"] if mine else 0})     # the sidebar's order (#5457)
        rows += [x for n, x in enumerate(mine) if n < VIEW_PER_FEED or x["id"] in kept]
    known = {f["id"] for f in feeds}
    rows += [x for x in items.values() if x["feed"] not in known and x["id"] in kept]    # kept from a removed feed
    rows.sort(key=lambda x: x["published"], reverse=True)
    for x in rows:
        # A picture trimmed from the cache (offline.py) isn't shown as an empty frame
        if x.get("image") and not os.path.exists(x["image"].get("path") or ""):
            x["image"] = None
        x["read"] = x["id"] in read
        x["saved"] = x["id"] in saved
        x["later"] = later.get(x["id"], 0)      # when it went into Read later (0: not there); the newest first there
        x["score"] = scores.get(x["id"], 0)
    out({"now": int(time.time()), "offline": offline.since(), "feeds": feed_rows, "items": rows})


def mark(ids, key, on):
    with store.locked():
        state = store.load(store.STATE, {})
        bag = state.setdefault(key, {})
        for i in ids:
            if on:
                bag.setdefault(i, int(time.time()))
            else:
                bag.pop(i, None)
        store.save(store.STATE, state)


def listing(key, as_json):
    """The saved articles, or Read later's, the newest put there first: as JSON, or one a line."""
    items = store.load(store.ITEMS, {})
    bag = store.load(store.STATE, {}).get(key, {})
    rows = sorted((dict(items[i], added=t) for i, t in bag.items() if i in items), key=lambda x: x["added"], reverse=True)
    if as_json:
        out([{k: x.get(k) for k in ("id", "feed", "title", "link", "author", "published", "added")} for x in rows])
        return
    states = store.load(store.FEED_STATE, {})
    names = {f["id"]: shown_name(f, states.get(f["id"], {})) for f in store.feeds()}
    for x in rows:
        print("%s  %s  %s  %s" % (x["id"], names.get(x["feed"], "-"), x.get("title", ""), x.get("link", "")))


def seen_feed(fid):
    items = store.load(store.ITEMS, {})
    mark([k for k, v in items.items() if fid == "all" or v["feed"] == fid], "read", True)


def opened(iid):
    with store.locked():
        items = store.load(store.ITEMS, {})
        state = store.load(store.STATE, {})
        state.setdefault("read", {}).setdefault(iid, int(time.time()))
        if iid in items:
            opens = state.setdefault("opens", {})
            opens[items[iid]["feed"]] = opens.get(items[iid]["feed"], 0) + 1
        store.save(store.STATE, state)


def article_cmd(iid):
    it = store.load(store.ITEMS, {}).get(iid)
    if not it:
        raise SystemExit("No such article: " + iid)
    data = fetch.article_text(it)
    # Its picture too: article_text may have taken a bigger copy of it from the text (#5413)
    # A picture not fetched for want of a network has no file yet: left out, not an empty frame (fetched later)
    blocks = [b for b in data["blocks"] if b["t"] != "img" or b.get("path")]
    out({"id": iid, "blocks": blocks, "partial": bool(data.get("partial")), "error": data.get("error", ""),
         "image": it.get("image")})


def import_opml(path):
    root = ET.parse(path).getroot()
    feeds = store.feeds()
    have = {f["url"] for f in feeds}
    n = 0
    for o in root.iter("outline"):
        url = o.get("xmlUrl")
        if url and url not in have:
            feeds.append({"url": url, "title": o.get("title") or o.get("text") or ""})
            have.add(url)
            n += 1
    store.save_feeds(feeds)
    print("Added %d feeds. reader fetch fetches them." % n)


def export_opml():
    print('<?xml version="1.0" encoding="UTF-8"?>\n<opml version="2.0"><head><title>Reader</title></head><body>')
    for f in store.feeds():
        t = quoteattr(f["title"] or f["url"])
        print('  <outline type="rss" text=%s title=%s xmlUrl=%s/>' % (t, t, quoteattr(f["url"])))
    print("</body></opml>")


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    cmd, args = argv[0], argv[1:]
    if cmd == "add" and args:
        try:
            add(args[0])
        except SystemExit as e:     # the window reads the reason from stdout, a terminal from stderr too
            out({"error": str(e)})
            raise
    elif cmd == "remove" and args:
        remove(args[0])
    elif cmd == "rename" and len(args) == 2:
        rename(*args)
    elif cmd == "feeds":
        list_feeds("--json" in args)
    elif cmd == "fetch":
        done = fetch.fetch_all(set(a for a in args if a != "--feeds") or None)
        if offline.since():
            print("Offline: no feed answered. Fetched again once there is a network.")
            return
        for fid, st in done.items():
            if st.get("error"):
                print("%s: %s" % (fid, st["error"]), file=sys.stderr)
        print("%d new articles" % sum(st.get("new", 0) for st in done.values()))
        if "--feeds" not in args:
            got = offline.run()
            print("%d stories kept for reading offline" % got["ready"])
    elif cmd == "offline":
        out(offline.run())
    elif cmd == "view":
        view()
    elif cmd == "article" and args:
        article_cmd(args[0])
    elif cmd in ("seen", "unseen") and args:
        mark(args, "read", cmd == "seen")
    elif cmd in ("save", "unsave", "later", "unlater") and args:
        if cmd in ("save", "later"):        # an id mistyped would stay in state.json for good, listed nowhere
            items = store.load(store.ITEMS, {})
            unknown = [i for i in args if i not in items]
            if unknown:
                raise SystemExit("No such article: " + ", ".join(unknown))
        mark(args, "saved" if cmd in ("save", "unsave") else "later", cmd in ("save", "later"))
    elif cmd in ("saved", "read-later"):
        listing("saved" if cmd == "saved" else "later", "--json" in args)
    elif cmd == "seen-feed" and args:
        seen_feed(args[0])
    elif cmd == "opened" and args:
        opened(args[0])
    elif cmd == "import" and args:
        import_opml(args[0])
    elif cmd == "export":
        export_opml()
    elif cmd in ("items", "text", "add-new", "remove-feed", "restore", "put", "story", "local"):
        import claude               # Claude's tools' commands (mcp.json, #5548)
        claude.cli(cmd, args)
    elif cmd in ("library", "chapter", "pages", "position", "add-books"):
        import books                # only here: the feeds' commands start without the library's modules
        got = books.cli(cmd, args)
        if got is not None:
            out(got)
    else:
        raise SystemExit("Unknown command: %s (reader help)" % " ".join(argv))


if __name__ == "__main__":
    main(sys.argv[1:])
