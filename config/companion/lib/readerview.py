"""The Reader view's stories (#5420, protocol.md › Reader): the computer's Reader feeds and articles, read through the
Reader plugin's own commands, so the page has the desktop's stories, their order (lib/rank.py's score) and marks.

    GET  /api/reader                 {feeds, items, now, version}; ?since=VERSION answers {same: true} while unchanged
    GET  /api/reader/article/ID      {id, blocks, partial, error}: the text as the window's article shows it
    GET  /api/reader/img/NAME        a picture from Reader's cache (~/.cache/reader/images)
    POST /api/reader/MARK  {id}      MARK: opened, seen, unseen, save, unsave, later, unlater
    POST /api/reader/fetch           `reader fetch` started, in the background (the view's `fetching` while it runs);
                                     then the new stories' texts and pictures kept for reading offline (`offline`)

The view is `reader.py view` cut to what the page draws: a summary shortened, a picture's path made the address the
page asks for it by. Pictures come only from Reader's cache, never from the sites themselves: the page's CSP allows
only its own (server.py), and the stories' sites learn nothing of the device. An article's text is Reader's blocks,
whose markup is Qt's StyledText subset (lib/article.py: <b> <i> <a href> <br>); it is made HTML here again from the
text alone, every other tag escaped and a link only http(s), as the page puts it in with innerHTML.
A mark goes through `reader` (bin/reader), which reloads an open Reader window, so the desktop shows it at once.
Reader fetches only while its window is open, as when it opens and every half hour; the page asks for a fetch the same
way when the newest fetch is older than that (reader.js), so the stories are fresh with the window closed too.
Without the Reader plugin on, the home has no Reader card (state.py's plugins).
"""
import hashlib
import html
import json
import os
import re
import subprocess
import threading
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HELPER = REPO / "plugins/reader/lib/reader.py"     # the window's own commands, JSON out
COMMAND = REPO / "plugins/reader/bin/reader"         # the marks: as `reader later ID`, which reloads the window
MARKS = ("opened", "seen", "unseen", "save", "unsave", "later", "unlater")
SUMMARY_MAX = 320       # characters of a story's summary the page gets: a card shows a few lines of it
VIEW_TIMEOUT = 30
FETCH_TIMEOUT = 600     # every feed, with its new stories' pages and pictures
ARTICLE_TIMEOUT = 60    # an article not kept is read from its page, pictures and all (Reader's fetch.article_text)
ID = re.compile(r"^[0-9a-f]{6,40}$")
IMAGE = re.compile(r"^[0-9a-f]{20}\.(jpg|png|gif|webp)$")
IMAGE_TYPES = {"jpg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}


class Error(Exception):
    pass


def image_dir():
    """Reader's picture cache (its lib/store.py IMAGE_DIR)"""
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "reader/images"


def image_url(path):
    """The address the page asks for a cached picture by, or None for a path outside the cache"""
    if not isinstance(path, str):
        return None
    p = Path(path)
    if p.parent != image_dir() or not IMAGE.match(p.name):
        return None
    return "/api/reader/img/" + p.name


def image_file(name):
    """(path, content type) of /api/reader/img/NAME, or None: only a plain file of the cache, never a link out of it"""
    m = IMAGE.match(name or "")
    if not m:
        return None
    folder = image_dir()
    try:
        real = (folder / name).resolve(strict=True)
        if real.parent != folder.resolve(strict=True) or not real.is_file():
            return None
    except OSError:
        return None
    return str(real), IMAGE_TYPES[m[1]]


def _run(args, timeout):
    try:
        done = subprocess.run(["python3", str(HELPER), *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        raise Error("Reader didn't answer: %s" % e)
    if done.returncode:
        raise Error((done.stderr.strip().splitlines() or ["Reader failed"])[-1])
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Error("Reader's answer wasn't JSON")


def _short(text):
    text = " ".join(str(text or "").split())
    return text if len(text) <= SUMMARY_MAX else text[:SUMMARY_MAX].rsplit(" ", 1)[0] + "…"


def _picture(img):
    url = image_url((img or {}).get("path"))
    return {"url": url, "w": img.get("w") or 0, "h": img.get("h") or 0} if url else None


def slim(view):
    """`reader.py view`'s answer as the page gets it"""
    feeds = [{k: f.get(k) for k in ("id", "title", "site", "error", "unread", "count", "newest", "fetched")}
             for f in view.get("feeds", [])]
    items = []
    for x in view.get("items", []):
        items.append({"id": x.get("id"), "feed": x.get("feed"), "title": x.get("title") or "",
                      "link": x.get("link") or "", "author": x.get("author") or "", "published": x.get("published") or 0,
                      "summary": _short(x.get("summary")), "image": _picture(x.get("image")),
                      "words": x.get("words") or 0, "read": bool(x.get("read")), "saved": bool(x.get("saved")),
                      "later": x.get("later") or 0, "score": x.get("score") or 0})
    out = {"now": view.get("now", 0), "offline": bool(view.get("offline")), "feeds": feeds, "items": items}
    # Without the scores, which rank.py ages a little every second: the list changes with a fetch or a mark, and the
    # page keeps the order it got until then, as the window keeps its own until it loads again
    bare = [{k: v for k, v in x.items() if k != "score"} for x in items]
    out["version"] = hashlib.sha1(json.dumps([feeds, bare, out["offline"]], sort_keys=True).encode()).hexdigest()[:16]
    return out


def view(since=None, run=_run):
    got = slim(run(["view"], VIEW_TIMEOUT))
    if since and since == got["version"]:
        got = {"same": True, "version": got["version"], "now": got["now"]}    # now: for the page's stale()
    got["fetching"] = _fetcher is not None and _fetcher.is_alive() and (not _fed.is_set() or _again.is_set())
    return got


_fetcher = None
_fetch_lock = threading.Lock()
_fed = threading.Event()        # the feeds are in: the stories kept for offline come after, the list no longer waits
_again = threading.Event()      # a fetch asked for while the stories were being kept: the thread fetches once more


def fetch():
    """`reader fetch` in a thread of its own, one at a time: it takes a while, and the view says while it runs"""
    global _fetcher
    with _fetch_lock:
        if _fetcher is not None and _fetcher.is_alive():
            if _fed.is_set():
                _again.set()
        else:
            def run():
                while True:
                    _fed.clear()
                    _again.clear()
                    try:
                        subprocess.run([str(COMMAND), "fetch", "--feeds"], capture_output=True, timeout=FETCH_TIMEOUT)
                        _fed.set()
                        subprocess.run(["python3", str(HELPER), "offline"], capture_output=True, timeout=FETCH_TIMEOUT)
                    except (OSError, subprocess.SubprocessError):
                        pass
                    with _fetch_lock:
                        if not _again.is_set():
                            global _fetcher
                            _fetcher = None     # gone, under the lock: a fetch asked from now starts a thread again
                            return
            _fed.clear()
            _again.clear()
            _fetcher = threading.Thread(target=run, name="reader-fetch", daemon=True)
            _fetcher.start()
    return {"fetching": True}


class _Inline(HTMLParser):
    """StyledText's inline markup made the page's HTML: <b> <i> <br> and <a href> to http(s) kept, the rest as text"""
    KEEP = {"b": "b", "strong": "b", "i": "i", "em": "i"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.open = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.out.append("<br>")
        elif tag in self.KEEP:
            self.out.append("<%s>" % self.KEEP[tag])
            self.open.append(self.KEEP[tag])
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            if re.match(r"^https?://", href, re.I):
                self.out.append('<a href="%s" target="_blank" rel="noopener noreferrer">' % html.escape(href, quote=True))
                self.open.append("a")

    def handle_endtag(self, tag):
        name = self.KEEP.get(tag, tag)
        if name in self.open:
            while self.open:          # close what was opened inside it too: the page's markup stays whole
                last = self.open.pop()
                self.out.append("</%s>" % last)
                if last == name:
                    break

    def handle_data(self, data):
        self.out.append(html.escape(data, quote=False))

    def result(self):
        self.close()
        return "".join(self.out) + "".join("</%s>" % t for t in reversed(self.open))


def inline(text):
    p = _Inline()
    p.feed(str(text or ""))
    return p.result()


def blocks(raw):
    out = []
    for b in raw or []:
        t = b.get("t")
        if t == "img":
            url = image_url(b.get("path"))
            if url:
                out.append({"t": "img", "src": url, "w": b.get("iw") or 0, "h": b.get("ih") or 0,
                            "cap": str(b.get("cap") or "")})
        elif t in ("p", "h", "q", "li", "pre"):
            block = {"t": t, "h": inline(b.get("h"))}
            if t == "li":
                block["n"] = str(b.get("n") or "•")
            out.append(block)
    return out


def article(iid, run=_run):
    if not ID.match(iid or ""):
        raise Error("No such story")
    got = run(["article", iid], ARTICLE_TIMEOUT)
    return {"id": iid, "blocks": blocks(got.get("blocks")), "partial": bool(got.get("partial")),
            "error": str(got.get("error") or ""), "image": _picture(got.get("image"))}


def mark(what, iid):
    """A story's mark from the page, through `reader` (an open Reader window reloads)"""
    if what not in MARKS:
        raise Error("No such mark")
    if not ID.match(iid or ""):
        raise Error("No such story")
    try:
        done = subprocess.run([str(COMMAND), what, iid], capture_output=True, text=True, timeout=VIEW_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as e:
        raise Error("Reader didn't answer: %s" % e)
    if done.returncode:
        raise Error((done.stderr.strip().splitlines() or ["Reader failed"])[-1])
    return {"ok": True}


# The demo's stories (`companion serve --demo`, the website's pictures, the app's demo): made up, without pictures
DEMO_FEEDS = [("d1", "Night Desk"), ("d2", "Field Notes"), ("d3", "Small Machines")]
DEMO = [("a1", "d1", "City lights switch to amber at night as a quiet test ends", 2),
        ("a2", "d2", "A walk along the old railway, now a path through the birches", 5),
        ("a3", "d3", "Building a clock from a microcontroller and a strip of LEDs", 7),
        ("a4", "d1", "The night ferry gets a new timetable in spring", 11),
        ("a5", "d2", "Notes on a winter garden: what kept its green", 20),
        ("a6", "d3", "Why the small keyboard came back", 30),
        ("a7", "d1", "Libraries stay open late through the dark months", 40)]
DEMO_TEXT = ["This is the demo: Reader's stories come from your own feeds on your computer, here made up.",
             "Each story opens as its text, set in a large serif, without the site's menus around it. "
             "Read later and Saved are kept on the computer, the same in Reader's window."]


def demo_view(now):
    items = [{"id": i, "feed": f, "title": t, "link": "", "author": "", "published": int(now - h * 3600),
              "summary": DEMO_TEXT[0], "image": None, "words": 300, "read": n > 4, "saved": i == "a6",
              "later": int(now - 3600) if i == "a3" else 0, "score": 0 if n > 4 else 10 - n}
             for n, (i, f, t, h) in enumerate(DEMO)]
    feeds = [{"id": f, "title": t, "site": "", "error": "", "fetched": int(now), "count": sum(1 for x in items if x["feed"] == f),
              "unread": sum(1 for x in items if x["feed"] == f and not x["read"]),
              "newest": max(x["published"] for x in items if x["feed"] == f)} for f, t in DEMO_FEEDS]
    return slim({"now": int(now), "feeds": feeds, "items": items})


def demo_article(iid):
    if iid not in {i for i, *_ in DEMO}:
        raise Error("No such story")
    return {"id": iid, "blocks": [{"t": "p", "h": html.escape(p)} for p in DEMO_TEXT], "partial": False, "error": "",
            "image": None}


def get(parts, query, demo=False, now=0):
    """(code, body) for GET /api/reader/…, or (200, (path, content type)) for a picture"""
    try:
        if not parts:
            since = (query.get("since") or [None])[0]
            if demo:
                got = demo_view(now)
                same = since == got["version"]
                return 200, {"same": True, "version": got["version"], "now": got["now"]} if same else got
            return 200, view(since)
        if len(parts) == 2 and parts[0] == "article":
            return 200, demo_article(parts[1]) if demo else article(parts[1])
        if len(parts) == 2 and parts[0] == "img":
            found = image_file(parts[1])
            return (200, found) if found else (404, {"error": "No such picture"})
    except Error as e:
        return 404 if "No such" in str(e) else 502, {"error": str(e)}
    return 404, {"error": "Not found"}


def post(what, body, demo=False):
    """(code, body) for POST /api/reader/MARK {id}, or /api/reader/fetch"""
    iid = body.get("id") if isinstance(body, dict) else None
    if demo:
        return 409, {"error": "This is the demo: with your own computer, this happens there."}
    if what == "fetch":
        return 200, fetch()
    try:
        return 200, mark(what, iid)
    except Error as e:
        return 400 if "No such" in str(e) else 502, {"error": str(e)}
