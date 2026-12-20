"""Reader's commands for Claude's tools (mcp.json, #5548), all JSON out: what the feeds brought, a story's text, a feed
added or taken out in a way its undo can put back, and a story put in Saved or Read later (or taken out) with what it
was before. reader.py dispatches here; the window's own commands stay there.

  items [--feed ID] [--in saved|later] [--since HOURS] [--unread] [--ranked] [--limit N]
  text ID                 a story's text as plain text (its page read now if the fetch didn't keep it)
  add-new URL             a feed not among them yet (refused if it is), fetched at once
  remove-feed ID|URL      one feed, with what `restore` needs to put it back where it was
  restore URL AT TITLE    a removed feed back at its place AT, with its name TITLE ("" for its own), fetched again
  put saved|later on|off ID   a story into Saved or Read later, or out; before: what it was
  story ID                a story's id, title and whether it was read (for opening it in the window)
"""
import html
import json
import re
import sys
import time

import fetch
import rank
import store

SUMMARY_CHARS = 500     # a story's summary in a list: enough to tell what it is about, not the whole of a long one
TEXT_CHARS = 60000      # a story's text, at most: a long read whole, while the MCP's answer stays under its 100 000
DEFAULT_LIMIT = 50      # stories in one answer unless asked for more
LISTS = {"saved": "saved", "later": "later"}


def out(x):
    json.dump(x, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


def plain(h):
    """A block's text without its tags: what Claude reads (the window draws the tags)."""
    return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", h or ""))).strip()


def iso(t):
    import reader
    return reader.when(t)


def names():
    import reader       # its shown_name; imported late, as reader.py imports this module
    states = store.load(store.FEED_STATE, {})
    return {f["id"]: reader.shown_name(f, states.get(f["id"], {})) for f in store.feeds()}


def items(feed="", within="", since=0.0, unread=False, ranked=False, limit=DEFAULT_LIMIT):
    """The stories as Reader has them (fetched in the background), newest first or New's order (ranked)."""
    rows = store.load(store.ITEMS, {})
    state = store.load(store.STATE, {})
    read, saved, later = state.get("read", {}), state.get("saved", {}), state.get("later", {})
    feed_names = names()
    if feed and feed not in feed_names:
        hit = [f["id"] for f in store.feeds() if f["url"] == feed]
        if not hit:
            raise SystemExit("No such feed: %s (reader_feeds lists them)" % feed)
        feed = hit[0]
    cutoff = time.time() - since * 3600 if since else 0
    bag = {"saved": saved, "later": later}.get(within)
    picked = [x for x in rows.values()
              if (not feed or x["feed"] == feed) and (bag is None or x["id"] in bag)
              and x.get("published", 0) >= cutoff and not (unread and x["id"] in read)]
    if ranked:
        scores = rank.score_all(rows, read, state.get("opens", {}))
        picked.sort(key=lambda x: (scores.get(x["id"], 0), x.get("published", 0)), reverse=True)
    elif bag is not None:
        picked.sort(key=lambda x: bag[x["id"]], reverse=True)     # the newest put there first, as the window
    else:
        picked.sort(key=lambda x: x.get("published", 0), reverse=True)
    shown = []
    for x in picked[:limit]:
        summary = " ".join(plain(x.get("summary", "")).split())
        if len(summary) > SUMMARY_CHARS:
            summary = summary[:SUMMARY_CHARS].rsplit(" ", 1)[0] + " …"
        shown.append({"id": x["id"], "feed": x["feed"], "feed_name": feed_names.get(x["feed"], ""),
                      "title": x.get("title", ""), "link": x.get("link", ""), "author": x.get("author", ""),
                      "published": iso(x.get("published", 0)), "summary": summary, "words": x.get("words", 0),
                      "read": x["id"] in read, "saved": x["id"] in saved, "later": x["id"] in later})
    out({"now": iso(time.time()), "total": len(picked), "items": shown})


def text(iid):
    it = store.load(store.ITEMS, {}).get(iid)
    if not it:
        raise SystemExit("No such story: %s (reader_items gives the ids)" % iid)
    data = fetch.article_text(it)
    parts = []
    for b in data.get("blocks", []):
        if b.get("t") == "img":
            if b.get("cap"):
                parts.append("[Picture: %s]" % b["cap"])
            continue
        t = plain(b.get("h", ""))
        if not t:
            continue
        lead = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "li": "- ", "quote": "> ",
                "blockquote": "> "}.get(b.get("t"), "")
        parts.append(lead + t)
    body = "\n\n".join(parts)
    cut = len(body) > TEXT_CHARS
    out({"id": iid, "title": it.get("title", ""), "link": it.get("link", ""), "feed_name": names().get(it["feed"], ""),
         "author": it.get("author", ""), "published": iso(it.get("published", 0)),
         "text": body[:TEXT_CHARS] + ("\n\n[… cut here: the rest is on its page]" if cut else ""),
         "partial": bool(data.get("partial")) or cut, "error": data.get("error", "")})


def add_new(url):
    import reader
    feed_url, parsed = reader.find_feed(url)
    have = next((f for f in store.feeds() if f["id"] == store.feed_id(feed_url)), None)
    if have:
        raise SystemExit("Already among the feeds: %s (%s)" % (names().get(have["id"], feed_url), have["id"]))
    reader.add(feed_url, (feed_url, parsed))     # names it and fetches it


def remove_feed(which):
    import reader
    feeds = store.feeds()
    at = next((n for n, f in enumerate(feeds) if which in (f["id"], f["url"])), None)
    if at is None:
        raise SystemExit("No such feed: %s (reader_feeds lists them)" % which)
    f = feeds[at]
    name = names().get(f["id"], f["url"])
    with _quiet():
        reader.remove(f["id"])
    out({"id": f["id"], "url": f["url"], "title": f["title"], "name": name, "at": at})


def restore(url, at, title):
    """remove-feed's undo: the feed where it was, with the name it had, its stories fetched again (unread)."""
    feeds = store.feeds()
    fid = store.feed_id(url)
    if not any(f["id"] == fid for f in feeds):
        feeds.insert(max(0, min(int(at), len(feeds))), {"url": url, "title": title})
        store.save_feeds(feeds)
    state = fetch.fetch_all({fid}).get(fid, {})
    out({"id": fid, "url": url, "name": names().get(fid, url), "new": state.get("new", 0),
         "error": state.get("error", "")})


def put(which, on, iid):
    import reader
    key = LISTS.get(which)
    if not key or on not in ("on", "off"):
        raise SystemExit("reader put saved|later on|off ID")
    it = store.load(store.ITEMS, {}).get(iid)
    if not it:
        raise SystemExit("No such story: %s (reader_items gives the ids)" % iid)
    before = "on" if iid in store.load(store.STATE, {}).get(key, {}) else "off"
    reader.mark([iid], key, on == "on")
    title = it.get("title", "") or iid
    named = "Saved" if key == "saved" else "Read later"
    said = ("Put %s in %s" if on == "on" else "Took %s out of %s") % (title, named)
    out({"id": iid, "title": it.get("title", ""), "list": which, "state": on, "before": before, "said": said})


def story(iid):
    it = store.load(store.ITEMS, {}).get(iid)
    if not it:
        raise SystemExit("No such story: %s (reader_items gives the ids)" % iid)
    was = iid in store.load(store.STATE, {}).get("read", {})
    out({"id": iid, "title": it.get("title", ""), "feed": it["feed"], "mark": "seen" if was else "unseen"})


class _quiet:
    """reader.remove prints a line for the terminal; the tool's answer is JSON alone."""
    def __enter__(self):
        self.was, sys.stdout = sys.stdout, open("/dev/null", "w")

    def __exit__(self, *exc):
        sys.stdout.close()
        sys.stdout = self.was


def _opt(args, name, default):
    if name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            raise SystemExit(name + " needs a value")
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return default


def cli(cmd, args):
    args = [a for a in args if a not in ("--json", "--")]
    if cmd == "items":
        unread, ranked = "--unread" in args, "--ranked" in args
        args = [a for a in args if a not in ("--unread", "--ranked")]
        try:
            limit = int(_opt(args, "--limit", DEFAULT_LIMIT))
            since = float(_opt(args, "--since", 0))
        except ValueError:
            raise SystemExit("--limit and --since take numbers")
        within = _opt(args, "--in", "")
        if within and within not in LISTS:
            raise SystemExit("--in saved or --in later")
        items(_opt(args, "--feed", ""), within, since, unread, ranked, max(1, limit))
    elif cmd == "text" and len(args) == 1:
        text(args[0])
    elif cmd == "add-new" and len(args) == 1:
        add_new(args[0])
    elif cmd == "remove-feed" and len(args) == 1:
        remove_feed(args[0])
    elif cmd == "restore" and len(args) == 3:
        restore(*args)
    elif cmd == "put" and len(args) == 3:
        put(*args)
    elif cmd == "story" and len(args) == 1:
        story(args[0])
    else:
        raise SystemExit("Unknown command: %s %s (reader help)" % (cmd, " ".join(args)))
