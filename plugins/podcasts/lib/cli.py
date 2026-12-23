"""The podcasts command (../README.md › Commands): prints for a person, or JSON with --json."""
import argparse
import json
import os
import re
import sys
import time

import changes
import covers
import directory
import episodes
import fetch
import media
import news
import store
import suggest
import window


def clock(secs):
    secs = int(secs)
    h, m, s = secs // 3600, secs // 60 % 60, secs % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def seconds(text):
    """90, 1:30 or 1:02:03"""
    if not re.fullmatch(r"\d{1,6}(\.\d+)?|\d{1,4}(:[0-5]?\d){1,2}", text):
        raise argparse.ArgumentTypeError("%s isn't a time (90, 1:30, 1:02:03)" % text)
    n = 0
    for part in text.split(":"):
        n = n * 60 + float(part)
    return n


def country(text):
    if not re.fullmatch(r"[A-Za-z]{2}", text):
        raise argparse.ArgumentTypeError("%s isn't a country (FI, SE, US)" % text)
    return text.upper()


def day(at):
    return time.strftime("%Y-%m-%d", time.localtime(at)) if at else "no date   "


def short(e):
    return e["id"].partition("/")[2][:8]


def episode_line(e):
    state = "heard" if e["played"] else "at " + clock(e["place"]) if e["place"] else "in Up Next" if e["queued"] else ""
    return "%s  %s  %s · %s%s%s" % (short(e), day(e["published"]), e["podcast"], e["title"],
                                    "  (%s)" % clock(e["secs"]) if e["secs"] else "", "  [%s]" % state if state else "")


def podcast_line(p):
    return "%s  %s%s  (%d episodes)%s" % (p["id"][:8], p["title"], " · " + p["author"] if p["author"] else "",
                                          p["episodes"], "  ! " + p["error"] if p["error"] else "")


def show(rows, line, none):
    print("\n".join(line(r) for r in rows) or none)


def cmd_search(a):
    rows = directory.search(" ".join(a.words), a.limit, a.country)
    return rows, lambda: show(rows, lambda p: "%s  %s%s%s\n          %s" % (
        p["apple"].ljust(10), p["title"], " · " + p["author"] if p["author"] else "",
        "  [subscribed]" if p["subscribed"] else "", p["feed"]), "Nothing found.")


def cmd_suggest(a):
    rows = suggest.suggest(" ".join(a.words), a.country)
    return rows, lambda: show(rows, lambda p: "%s%s\n  %s\n  Newest: %s%s\n  %s\n" % (
        p["title"], " · " + p["author"] if p["author"] else "", p["why"], p["newest"]["title"],
        " (%s)" % clock(p["newest"]["secs"]) if p["newest"]["secs"] else "", p["feed"]),
        "Nothing Claude thought of is in Apple's directory: say it another way.")


def cmd_show(a):
    doc, found = changes.preview(a.podcast)
    eps = episodes.of_podcast(doc["id"], doc)[:a.limit or None]
    p = episodes.podcast(doc["id"], doc)
    p["image"] = p["image"] or (found or {}).get("image", "")

    def text():
        print("%s%s%s\n%s\n" % (p["title"], " · " + p["author"] if p["author"] else "",
                               "  [subscribed]" if p["subscribed"] else "", p["about"]))
        show(eps, episode_line, "No episodes.")
    return {**p, "items": eps}, text


def cmd_subscribe(a):
    p = changes.subscribe(a.podcast)
    news.announce()         # its baseline now: an episode that comes before the next sync is news
    return p, lambda: print("%s %s (%d episodes)." % ("Subscribed to" if p["new"] else "Already subscribed to", p["title"],
                                                      p["episodes"]))


def cmd_unsubscribe(a):
    p = changes.unsubscribe(a.podcast)
    return p, lambda: print("Unsubscribed from %s. To take it back: podcasts subscribe %s" % (p["title"], p["feed"]))


def cmd_list(a):
    rows = episodes.subscriptions()
    return rows, lambda: show(rows, podcast_line, "No subscriptions yet: podcasts search WORDS, podcasts subscribe ADDRESS")


def cmd_new(a):
    rows = episodes.new(a.days)
    return rows, lambda: show(rows, episode_line, "No new episodes in %d days." % a.days)


def cmd_queue(a):
    if a.do in ("add", "remove", "move") and not a.episode:
        raise store.Error("Which episode? podcasts queue %s EPISODE" % a.do)
    if a.do == "add":
        changes.queue_add(a.episode, a.first, a.feed, a.at)
    elif a.do == "remove":
        changes.queue_remove(a.episode)
    elif a.do == "move":
        if a.to is None or a.to < 1:
            raise store.Error("Where to? podcasts queue move EPISODE 1 (the first)")
        changes.queue_move(a.episode, a.to)
    elif a.do == "clear":
        changes.queue_clear()
    rows = episodes.up_next()
    return rows, lambda: show(rows, episode_line, "Up Next is empty.")


def listened(ep):
    """An episode's place after a change, for the reply."""
    p = store.place(ep)
    p = {"id": ep, "place": p["place"], "played": p["played"], "secs": p.get("secs", 0), "at": p["at"],
         "by": p.get("by", "")}
    return p, lambda: print("%s: %s%s" % (ep, "heard" if p["played"] else clock(p["place"]),
                                          " (%s)" % p["by"] if p["by"] else ""))


def cmd_place(a):
    if a.seconds is None:
        return listened(changes._snapshot(a.episode, a.feed)["id"])
    ep = changes.place(a.episode, a.seconds, a.length, a.feed)
    if a.push:
        window.push()
    return listened(ep)


def cmd_played(a):
    return listened(changes.played(a.episode, a.command == "played", a.feed))


def cmd_now(a):
    if a.none:
        changes.stop()
    elif a.episode:
        changes.start(a.episode, a.feed)
    e = episodes.playing()
    return e, lambda: print(episode_line(e) if e else "Nothing plays.")


def megabytes(n):
    return "%d MB" % max(1, round(n / 1e6))


def cmd_download(a):
    """--lines (the window's): a JSON line as it comes, {"got": bytes, "size": of how many, 0 when not said}"""
    if a.remove:
        here = media.have()
        ep = a.episode if a.episode in here else changes._snapshot(a.episode, a.feed)["id"]     # its podcast may be gone
        media.remove(ep)
        return {"id": ep, "bytes": 0}, lambda: print("Removed from this computer." if ep in here else "It isn't on this computer.")
    snap = changes._snapshot(a.episode, a.feed)

    def tell(got, size):
        if a.lines:
            print(json.dumps({"got": got, "size": size}), flush=True)
        elif sys.stderr.isatty() and not a.json:
            print("\r%s%s " % (megabytes(got), " of " + megabytes(size) if size else ""), end="", file=sys.stderr, flush=True)
    media.download(snap, "queue" if a.queued else "hand", tell)
    n = media.have().get(snap["id"], 0)
    return {"id": snap["id"], "bytes": n}, lambda: print("%s is on this computer (%s)." % (snap["title"], megabytes(n)))


def cmd_downloads(a):
    rows = []
    for ep, n in media.have().items():
        try:
            rows.append({**episodes.with_place(episodes.find(ep), set()), "bytes": n})
        except store.Error:         # its podcast is no longer known here
            rows.append({"id": ep, "title": ep, "podcast": "", "bytes": n})
    return rows, lambda: show(rows, lambda e: "%s  %s · %s  (%s)" % (short(e), e["podcast"], e["title"], megabytes(e["bytes"])),
                              "Nothing downloaded.")


def cmd_view(a):
    return window.view(), lambda: print("For the window: --json")


def cmd_watch(a):
    try:
        window.watch()
    except (BrokenPipeError, KeyboardInterrupt):        # the window has gone
        os._exit(0)


def cmd_covers(a):
    covers.get(a.urls, lambda url, path: print(json.dumps({"url": url, "path": path}), flush=True))
    return {}, lambda: None


def cmd_fetch(a):
    if a.timer and store.hub_fetches():
        errors = {}
    else:
        errors = fetch.fetch()
    told = news.announce()
    d = {"errors": errors, "new": told}

    def text():
        show(told, episode_line, "Nothing new.")
        for pid, why in errors.items():
            print("%s: %s" % (episodes.podcast(pid)["title"], why), file=sys.stderr)
    return d, (lambda: None) if a.timer else text


def cmd_announce(a):
    told = news.announce()
    return told, lambda: show(told, episode_line, "Nothing new.")


def parser():
    p = argparse.ArgumentParser(prog="podcasts", description="Podcasts: search, subscriptions, Up Next and how far you are.")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name, fn, text, *names, feed=False):
        s = sub.add_parser(name, help=text, description=text)
        for n in names:
            s.add_argument(n)
        if feed:
            s.add_argument("--feed", metavar="ADDRESS", help="the episode is of this podcast, not subscribed to")
        s.add_argument("--json", action="store_true")
        # The window's: answer with its view, and with the page of the podcast it shows
        s.add_argument("--view", nargs="?", const="", metavar="PODCAST", help=argparse.SUPPRESS)
        s.add_argument("--also", default="", metavar="EPISODE,…", help=argparse.SUPPRESS)
        s.set_defaults(fn=fn)
        return s
    s = add("search", cmd_search, "find podcasts in Apple's directory")
    s.add_argument("words", nargs="+")
    s.add_argument("--country", help="the store asked, FI (default: your locale's)")
    s.add_argument("--limit", type=int, default=directory.LIMIT)
    s = add("suggest", cmd_suggest, "podcasts Claude suggests by what you are into")
    s.add_argument("words", nargs="+")
    s.add_argument("--country", type=country, help="your country, FI (default: your locale's)")
    s = add("show", cmd_show, "a podcast and its episodes, subscribed to or not", "podcast")
    s.add_argument("--limit", type=int, default=0)
    add("subscribe", cmd_subscribe, "subscribe by a feed's address, an Apple Podcasts address or its number", "podcast")
    add("unsubscribe", cmd_unsubscribe, "end a subscription (its name, id or address)", "podcast")
    add("list", cmd_list, "the subscriptions")
    s = add("new", cmd_new, "new episodes, the newest first")
    s.add_argument("--days", type=int, default=episodes.NEW_DAYS)
    s = add("queue", cmd_queue, "Up Next: list, add, remove, move, clear", feed=True)
    s.add_argument("do", nargs="?", default="list", choices=("list", "add", "remove", "move", "clear"))
    s.add_argument("episode", nargs="?")
    s.add_argument("to", nargs="?", type=int, help="move: its new place, 1 the first")
    s.add_argument("--first", action="store_true", help="add: before the others")
    s.add_argument("--at", type=int, help="add: to this place, 1 the first")
    s = add("place", cmd_place, "how far an episode is, or set it (90, 1:30, 1:02:03)", "episode", feed=True)
    s.add_argument("seconds", nargs="?", type=seconds)
    s.add_argument("--length", type=seconds, default=0, help="its real length, when the player knows it")
    s.add_argument("--push", action="store_true", help="and to the Hub at once")
    add("played", cmd_played, "mark an episode heard", "episode", feed=True)
    add("unplayed", cmd_played, "mark an episode not heard", "episode", feed=True)
    s = add("now", cmd_now, "what plays or played last; with an episode, that one plays now", feed=True)
    s.add_argument("episode", nargs="?")
    s.add_argument("--none", action="store_true", help="nothing does")
    s = add("fetch", cmd_fetch, "fetch every subscription's feed now")
    s.add_argument("--timer", action="store_true", help=argparse.SUPPRESS)      # quiet, and only where no Hub fetches
    s = add("download", cmd_download, "get an episode onto this computer, or --remove it", "episode", feed=True)
    s.add_argument("--remove", action="store_true")
    s.add_argument("--queued", action="store_true", help=argparse.SUPPRESS)
    s.add_argument("--lines", action="store_true", help=argparse.SUPPRESS)
    add("downloads", cmd_downloads, "the episodes on this computer")
    add("view", cmd_view, "all the window shows, as JSON")
    add("watch", cmd_watch, "a line at each change (the window runs this)")
    s = add("covers", cmd_covers, "pictures' files, a JSON line each (the window runs this)")
    s.add_argument("urls", nargs="+")
    add("announce", cmd_announce, "send podcast.episode for what a sync brought (the sync runs this)")
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        data, text = a.fn(a)
        if a.view is not None:
            data = window.view(a.view, [ep for ep in a.also.split(",") if ep])
    except (store.Error, store.file_lock.Busy) as e:
        if a.json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            print("podcasts: %s" % e, file=sys.stderr)
        return 1
    if a.json or a.view is not None:
        print(json.dumps(data, ensure_ascii=False, indent=None if a.view is not None else 1))
    else:
        text()
    return 0


if __name__ == "__main__":
    sys.exit(main())
