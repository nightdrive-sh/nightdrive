"""Podcasts' commands for Claude's tools (../mcp.json, #5742), all JSON out, on the computer and on the Hub's machine
(config/mcp/hub_profile.py: Ask Claude with the computer off). What they do goes through changes.py, as the window's.

  search [--country FI] [--limit N] -- WORDS     Apple's directory
  list                                           the subscriptions, Up Next and what plays
  episodes [--days N] [--limit N] [PODCAST]      a podcast's newest episodes, or the new ones of every subscription
  subscribe PODCAST, unsubscribe PODCAST         resubscribe PODCAST: unsubscribe's undo
  queue next|end|out EPISODE                     requeue PLACE EPISODE: its undo (0: out of it)
  playing                                        what plays, before `podcasts play-episode`
  unplay WAS EPISODE PLACE HEARD                 play-episode's undo, the window's part aside

PODCAST is a number of Apple's directory or an id these gave, never an address, and what is read is the public web only:
Claude reads notes and mail beside this, and an address of its own making would carry what is in them to anyone, on the
Hub too, where no card asks. A feed's address isn't told either: a private one opens the feed.
"""
import argparse
import json
import re
import sys
import time

import changes
import directory
import episodes
import fetch
import known
import news
import podfeed
import store

ABOUT = 400         # characters of what one is about, in a list
APPLE = re.compile(r"\d{5,15}")
ID = re.compile(r"[0-9a-f]{16}")


def short(text):
    text = " ".join((text or "").split())
    return text if len(text) <= ABOUT else text[:ABOUT].rsplit(" ", 1)[0] + " …"


def when(at):
    return time.strftime("%Y-%m-%dT%H:%M", time.localtime(at)) if at else ""


def podcast(p):
    return {"podcast": p["id"], "title": p["title"], "author": p["author"], "episodes": p["episodes"], "latest": when(p["latest"]),
            "subscribed": p["subscribed"]}


def episode(e, about=True):
    row = {"id": e["id"], "title": e["title"], "podcast": e["podcast"], "published": when(e["published"]),
           "minutes": round(e["secs"] / 60), "heard": e["played"], "place_minutes": round(e["place"] / 60), "in_up_next": e["queued"]}
    return {**row, "about": short(e["about"])} if about else row


def no_address(text):
    """An error without the address it names: a private feed's may have its key in the path."""
    return re.sub(r"https?://\S*[^\s:]", "Its feed", text)


def address(ref):
    """The feed of a podcast by what these tools call it."""
    if ID.fullmatch(ref):
        feed = (store.read("subs/%s.json" % ref) or {}).get("feed") or known.feed(ref)
        if feed:
            return feed
    # An id of digits alone is known here, and was found above
    if APPLE.fullmatch(ref):
        return directory.lookup(ref)["feed"]
    raise store.Error("No podcast %s here: podcasts_search and podcasts_list give what to call one" % ref)


def subscribed(ref):
    """Its id, when it is one of the subscriptions."""
    pid = ref if ID.fullmatch(ref) else podfeed.feed_id(address(ref))
    if pid not in store.ids("subs"):
        raise store.Error("No subscription %s: podcasts_list gives them" % ref)
    return pid


def snapshot(ep):
    """An episode by its whole id. Of a podcast not subscribed to, its feed is read again when it isn't kept here."""
    pid = ep.partition("/")[0]
    if pid not in store.ids("subs"):
        for e in store.queue() + [store.now()]:
            if e and e["id"] == ep:
                return changes._snapshot(ep)
        return changes._snapshot(ep, known.feed(pid) or None)
    return changes._snapshot(ep)


def place_in_queue(ep):
    return next((i for i, e in enumerate(store.queue(), 1) if e["id"] == ep), 0)


def cmd_search(a):
    rows = directory.search(" ".join(a.words), a.limit, a.country)
    return {"podcasts": [{"podcast": p["apple"], "title": p["title"], "author": p["author"], "genre": p["genre"],
                          "episodes": p["count"], "subscribed": p["subscribed"]} for p in rows]}


def cmd_list(a):
    now = episodes.playing()
    return {"podcasts": [{**podcast(p), "error": p["error"]} for p in episodes.subscriptions()],
            "up_next": [episode({**e, "about": ""}, False) for e in episodes.up_next()],
            "playing": episode({**now, "about": ""}, False) if now else None}


def cmd_episodes(a):
    if not a.podcast:
        rows = episodes.new(a.days)
        return {"total": len(rows), "items": [episode(e) for e in rows[:a.limit]]}
    if a.podcast in store.ids("subs"):
        doc = changes.preview(a.podcast)[0]
    else:
        doc = changes.preview(address(a.podcast))[0]
    rows = episodes.of_podcast(doc["id"], doc)
    return {**podcast(episodes.podcast(doc["id"], doc)), "about": short(doc["about"]), "total": len(rows),
            "items": [episode(e) for e in rows[:a.limit]]}


def cmd_subscribe(a):
    p = changes.subscribe(address(a.podcast))
    if not p["new"]:        # its undo would end a subscription of the user's own
        raise store.Error("Already subscribed to %s" % p["title"])
    news.announce()
    return podcast(p)


def cmd_unsubscribe(a):
    return podcast(changes.unsubscribe(subscribed(a.podcast)))


def cmd_queue(a):
    snap = snapshot(a.episode)
    ep, was = snap["id"], place_in_queue(snap["id"])
    if (store.now() or {}).get("id") == ep and a.where != "out":
        raise store.Error("%s is what plays, or played last" % snap["title"])
    if a.where == "out":
        if not was:
            raise store.Error("%s isn't in Up Next" % snap["title"])
        changes.queue_remove(ep)
    else:
        put(snap, 1 if a.where == "next" else None)
    said = {"next": "%s plays next", "end": "Added %s to Up Next", "out": "Removed %s from Up Next"}[a.where] % snap["title"]
    return {"id": ep, "title": snap["title"], "podcast": snap["podcast"], "was": was, "place": place_in_queue(ep), "said": said}


def put(snap, at):
    with store.locked():
        rest = [e for e in store.queue() if e["id"] != snap["id"]]
        rest.insert(len(rest) if at is None else at - 1, snap)
        store.set_queue(rest)


def cmd_requeue(a):
    snap = snapshot(a.episode)
    if a.place:
        put(snap, a.place)
    else:
        changes.queue_remove(snap["id"])
    return {"id": snap["id"], "place": place_in_queue(snap["id"])}


def cmd_playing(a):
    return {"was": (store.now() or {}).get("id", "")}


def cmd_episode(a):
    snap = snapshot(a.episode)
    return {"id": snap["id"], "title": snap["title"], "podcast": snap["podcast"], "place": place_in_queue(snap["id"]),
            "heard": "yes" if store.place(snap["id"])["played"] else "no",
            "feed": "" if snap["id"].partition("/")[0] in store.ids("subs") else known.feed(snap["id"].partition("/")[0])}


def cmd_unplay(a):
    if a.was != a.episode:      # else it only went on, and its pause was all there is to undo
        changes.unstart(a.episode, a.was, a.place, a.heard == "yes")
    return {"id": a.episode, "playing": a.was}


def parser():
    p = argparse.ArgumentParser(prog="podcasts claude")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, fn, *args):
        s = sub.add_parser(name)
        for n in args:
            s.add_argument(n)
        s.set_defaults(fn=fn)
        return s
    s = add("search", cmd_search)
    s.add_argument("words", nargs="+")
    s.add_argument("--country")
    s.add_argument("--limit", type=int, default=10)
    add("list", cmd_list)
    s = add("episodes", cmd_episodes)
    s.add_argument("podcast", nargs="?")
    s.add_argument("--days", type=int, default=episodes.NEW_DAYS)
    s.add_argument("--limit", type=int, default=20)
    add("subscribe", cmd_subscribe, "podcast")
    add("resubscribe", cmd_subscribe, "podcast")
    add("unsubscribe", cmd_unsubscribe, "podcast")
    s = add("queue", cmd_queue)
    s.add_argument("where", choices=("next", "end", "out"))
    s.add_argument("episode")
    s = add("requeue", cmd_requeue)
    s.add_argument("place", type=int)
    s.add_argument("episode")
    add("playing", cmd_playing)
    add("episode", cmd_episode, "episode")
    s = add("unplay", cmd_unplay)
    s.add_argument("was")
    s.add_argument("episode")
    s.add_argument("place", type=int)
    s.add_argument("heard", choices=("yes", "no"))
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    fetch.public_only()
    try:
        print(json.dumps(a.fn(a), ensure_ascii=False))
    except (store.Error, store.file_lock.Busy) as e:
        print(no_address(str(e)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
