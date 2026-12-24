"""Apple's podcast directory (the iTunes Search API, no key): podcasts found by words, and one by its Apple address or
number. Only the words, the number and the country go there. A podcast without a feed (Apple's own paid ones) is left
out, as nothing else could play it."""
import json
import os
import re
from urllib.parse import urlencode

import podfeed
import store
import web

API = os.environ.get("NIGHTDRIVE_PODCASTS_DIRECTORY") or "https://itunes.apple.com"     # the tests' own server
LIMIT = 25
APPLE = re.compile(r"https?://(?:podcasts|itunes)\.apple\.com/\S*?/id(\d{1,15})|(?:id)?(\d{5,15})")


def country():
    """The store whose podcasts come first: the user's locale's (fi_FI: FI)."""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        m = re.match(r"[a-z]{2,3}_([A-Z]{2})\b", os.environ.get(name) or "")
        if m:
            return m.group(1)
    return "US"


def ask(what, **query):
    data = web.get("%s/%s?%s" % (API, what, urlencode(query)), local=bool(os.environ.get("NIGHTDRIVE_PODCASTS_DIRECTORY")))
    try:
        rows = json.loads(data)["results"]
        rows = [r for r in rows if isinstance(r, dict)]
    except (ValueError, KeyError, TypeError):
        raise store.Error("Apple's directory gave an answer that can't be read: try again") from None
    subs, out = set(store.ids("subs")), []
    for r in rows:
        feed = podfeed.feed_url(r["feedUrl"]) if isinstance(r.get("feedUrl"), str) else ""
        pid = podfeed.feed_id(feed) if feed else ""
        if not feed or any(pid == o["id"] for o in out):
            continue
        out.append({"id": pid, "title": podfeed.text(str(r.get("collectionName") or ""), podfeed.LINE),
                    "author": podfeed.text(str(r.get("artistName") or ""), podfeed.LINE), "feed": feed,
                    "image": podfeed.web_url(str(r.get("artworkUrl600") or r.get("artworkUrl100") or "")),
                    "genre": podfeed.text(str(r.get("primaryGenreName") or ""), 80), "apple": str(r.get("collectionId") or ""),
                    "count": r["trackCount"] if isinstance(r.get("trackCount"), int) else 0, "subscribed": pid in subs})
    return out


def search(words, limit=LIMIT, where=None):
    if not words.strip():
        raise store.Error("Search for what?")
    return ask("search", media="podcast", entity="podcast", term=words, limit=max(1, min(200, limit)),
               country=(where or country()).upper())


def lookup(ref):
    """The podcast of an Apple address or number, or None when ref is neither."""
    m = APPLE.fullmatch(ref.strip().partition("?")[0])
    if not m:
        return None
    found = ask("lookup", id=m.group(1) or m.group(2), entity="podcast")
    if not found:
        raise store.Error("Apple's directory has no podcast %s with a feed" % ref)
    return found[0]
