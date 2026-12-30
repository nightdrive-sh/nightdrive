"""Reader's side of the Hub's sync (#6375): what Reader keeps (feeds.json, state.json, the saved stories) and the folder the
Hub carries (~/.local/share/nightdrive/reader, merge.py's files) brought to the same, both ways, before and after each
sync (config/hub/lib/reader_rule.py).

Only the sync touches that folder. Everything in it merges by its own times, so an exchange loses nothing whichever side
is behind, lost or empty: what is missing on one side comes from the other, and only what was taken away with its time is
taken away. Not carried: the articles (each device fetches its own), the pictures, the books, the place in the window and
`gone`, the stories this device dropped (another keeps its stories for another time).

A story in Saved or Read later goes along, with its text as soon as there is one, as its feed may have dropped it. It is
written once, by whichever device had it first, and goes when it is taken out of both.
"""
import contextlib
import json
import os
import re
import tempfile
import time
import uuid

import feedlog
import marks
import merge
import store

SLACK = 2               # days: an old mark isn't added to the folder just before another device's clock would drop it
ANEW = ".anew"          # in the folder: the files made there with nothing to go by, for the rule's begin()
TAGS = re.compile(r"<(?!/?(?:b|i|a|br)\b)[^>]*>?", re.I)      # all but article.py's own


def root():
    return os.path.join(os.path.dirname(store.DATA_DIR), "nightdrive/reader")


def _full(path):
    return os.path.join(root(), path)


def _read(path):
    try:
        with open(_full(path), "rb") as f:
            return merge.parse(path, f.read())
    except OSError:
        return None


def _write(path, data):
    full = _full(path)
    os.makedirs(os.path.dirname(full), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(full), prefix=".tmp-")    # 600: a private feed's address opens it
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, full)
    except BaseException:
        os.unlink(tmp)
        raise


def anew():
    """The files made here with no earlier one to go by, since the last sync that went through: the Hub's, if it has any,
    must be merged into them, not written over."""
    try:
        with open(_full(ANEW), encoding="utf-8") as f:
            # Not one lost since: forgotten by the sync, it wouldn't be fetched again
            return [p for p in json.load(f) if merge.ours(p) and os.path.exists(_full(p))]
    except (OSError, ValueError, TypeError):
        return []


def sent():
    """A sync went through."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_full(ANEW))


def drop_broken():
    """Files that don't read (cut off by a full disk or a power cut) go, before a sync: one gone is made again from what
    Reader has, or fetched from the Hub, while one that is there but broken would stay so for good."""
    for d, _, names in os.walk(root()):
        for name in names:
            path = os.path.relpath(os.path.join(d, name), root())
            if merge.ours(path) and _read(path) is None:
                with contextlib.suppress(OSError):
                    os.unlink(_full(path))


def listed(kind):
    """The stories whose stories/ or texts/ file is there."""
    try:
        return {n[:-5] for n in os.listdir(_full(kind)) if merge.ours("%s/%s" % (kind, n))}
    except OSError:
        return set()


# --- A story on its way ---

def pack_story(it):
    def text(key):
        return str(it.get(key) or "")
    return {"v": 1, "id": it["id"], "feed": text("feed"), "title": text("title"), "link": text("link"),
            "author": text("author"), "summary": text("summary"), "published": it.get("published") or 0,
            "words": it.get("words") or 0, "partial": bool(it.get("partial")),
            "picture": str((it.get("image") or {}).get("url") or it.get("picture") or "")}


def unpack_story(d, now):
    """An item for items.json. Its picture is fetched later (fetch.own_picture), and never from the local network: that
    is only for the feeds' own stories, fetched here (net.py)."""
    it = {k: d[k] for k in ("id", "feed", "title", "author", "summary", "published", "words", "partial")}
    it.update(link=d["link"] if web(d["link"]) else "", fetched=int(now), image=None, local=False)
    if web(d["picture"]):
        it["picture"] = d["picture"]
    return it


def web(url):
    return url.startswith(("http://", "https://"))


def _filled(path):
    """There and not left empty by a power cut; whether it reads isn't looked at, as this is asked of each at every sync."""
    try:
        return os.path.getsize(path) > 0
    except OSError:
        return False


def text_here(iid):
    """The story's text on this device, or None."""
    for path in (store.content_path(iid), store.saved_path(iid)):
        data = store.load(path, None)
        if isinstance(data, dict) and data.get("blocks") and data.get("source"):
            return data
    return None


def pack_text(data):
    """Without what is this device's own: the pictures' files and sizes."""
    blocks = [{k: str(b[k]) for k in ("t", "h", "n", "src", "cap") if b.get(k)} for b in data["blocks"] if b.get("t")]
    return {"v": 1, "source": str(data["source"]), "blocks": blocks}


def unpack_text(d):
    """As the fetch keeps a text whose pictures are still to come (fetch.article_text). Only the markup and addresses it
    could have itself: the text comes from the Hub."""
    blocks = []
    for b in d["blocks"]:
        if b["t"] == "img":
            if web(b.get("src", "")):
                blocks.append({"t": "img", "src": b["src"], "cap": b.get("cap", "")})
        elif b["t"] in ("p", "h", "q", "li", "pre"):
            blocks.append({"t": b["t"], "h": TAGS.sub("", b.get("h", "")), **({"n": b["n"]} if "n" in b else {})})
    return {"blocks": blocks, "source": d["source"]}


# --- The exchange ---

class Exchange:
    """Both sides as they are, and each brought up to the other in memory; apply() writes what differs. The caller holds
    the store's lock."""

    def __init__(self, now=None):
        self.now = now or time.time()
        self.state = store.load(store.STATE, {})
        self.items = store.load(store.ITEMS, {})
        self.was_state, self.was_items = json.dumps(self.state, sort_keys=True), set(self.items)
        self.write, self.drop, self.made = {}, [], []      # the folder's: {path: content}, paths to remove, new ones
        self.texts = {}             # {story: text} for store.saved_path
        self.rows = None            # feeds.json's new rows, when they change
        self.added, self.removed = set(), set()     # feeds
        self.feeds()
        self.marks()
        self.opens()
        self.stories()

    def put(self, path, have, doc):
        if doc != have:
            self.write[path] = merge.dump(doc)
            if have is None:
                self.made.append(path)

    def feeds(self):
        rows, broken = store.read_feeds()
        if rows is not None:
            feedlog.note(self.state, rows, self.now)
        have, both = _read(merge.FEEDS), feedlog.log(self.state)
        if have:
            both = merge.join(merge.FEEDS, both, have)
        if both["feeds"]:
            self.put(merge.FEEDS, have, both)
        self.state["feeds"], self.state["order"] = both["feeds"], both["order"]
        if broken:
            return              # being edited by hand, perhaps: left as it is, and taken in once it reads
        want = feedlog.rows(self.state)
        if want != (rows or []):
            before, after = {f["id"] for f in rows or []}, {f["id"] for f in want}
            self.rows, self.added, self.removed = want, after - before, before - after
            self.state["listed"] = [[f["id"], f["title"]] for f in want]

    def marks(self):
        mine = {}
        for iid in marks.every(self.state):
            if merge.ID.fullmatch(iid):
                m = merge.fresh(marks.get(self.state, iid), self.now, SLACK)
                if m:
                    mine.setdefault(merge.marks_path(iid), {})[iid] = m
        try:
            there = {"marks/" + n for n in os.listdir(_full("marks")) if merge.ours("marks/" + n)}
        except OSError:
            there = set()
        for path in sorted(there | set(mine)):
            have = _read(path)
            here = {"v": 1, "marks": mine.get(path, {})}
            both = merge.join(path, here, have) if have else here
            for iid, m in both["marks"].items():
                if iid in self.items or merge.fresh(m, self.now):
                    marks.take(self.state, iid, m)
            if both != have:        # what is old goes only with a change, not in a write of its own
                both["marks"] = {i: m for i, m in ((i, merge.fresh(m, self.now)) for i, m in both["marks"].items()) if m}
                if both["marks"] or have:
                    self.put(path, have, both)

    def opens(self):
        """Each device counts its own, under a name made up for it, and a feed's count is the sum (marks.opens)."""
        have = _read(merge.OPENS)
        mine = {i: n for i, n in self.state.get("opens", {}).items() if merge.FEED_ID.fullmatch(i)}
        if mine and not merge.DEVICE.fullmatch(str(self.state.get("device", ""))):
            self.state["device"] = uuid.uuid4().hex[:12]
        me = self.state.get("device")
        both = {"v": 1, "opens": {me: mine} if mine else {}}
        if have:
            both = merge.join(merge.OPENS, both, have)
        if both["opens"]:
            self.put(merge.OPENS, have, both)
        live = {f["id"] for f in feedlog.rows(self.state)}
        counts = {d: {i: n for i, n in c.items() if i in live} for d, c in both["opens"].items()}
        if me in counts:
            self.state["opens"] = {**self.state.get("opens", {}), **counts.pop(me)}
        if counts or "opens_elsewhere" in self.state:
            self.state["opens_elsewhere"] = counts

    def stories(self):
        packed, texts = listed("stories"), listed("texts")
        kept = {i for i in marks.every(self.state) if merge.ID.fullmatch(i) and merge.kept(marks.get(self.state, i))}
        for iid in sorted(kept):
            if iid not in self.items:
                d = _read(merge.story_path(iid)) if iid in packed else None
                if d:
                    self.items[iid] = unpack_story(d, self.now)
            elif iid not in packed:
                self.put(merge.story_path(iid), None, pack_story(self.items[iid]))
            if iid not in texts:
                data = text_here(iid)
                doc = pack_text(data) if data else None
                if doc and doc["blocks"]:
                    self.put(merge.text_path(iid), None, doc)
            elif not _filled(store.content_path(iid)) and not _filled(store.saved_path(iid)):
                d = _read(merge.text_path(iid))
                if d:
                    self.texts[iid] = unpack_text(d)
        # Only a story known to be taken out: with the marks lost, nothing says it was
        for iid in sorted((packed | texts) - kept):
            if marks.taken_out(self.state, iid):
                self.drop += [p for p, there in ((merge.story_path(iid), packed), (merge.text_path(iid), texts)) if iid in there]

    def apply(self):
        """Writes both sides; whether anything of Reader's own changed."""
        if self.made:
            _write(ANEW, json.dumps(sorted(set(anew()) | set(self.made))).encode())    # first: a crash after it only merges
        for path, data in self.write.items():
            _write(path, data)
        for path in self.drop:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(_full(path))
        for iid, data in self.texts.items():
            store.save(store.saved_path(iid), data)
        if self.rows is not None:
            store.save_feeds(self.rows)
        if self.removed:
            self.items = store.drop_feeds(self.removed, self.items, self.state)
        if set(self.items) != self.was_items:
            store.save(store.ITEMS, self.items)
        changed = json.dumps(self.state, sort_keys=True) != self.was_state
        if changed:
            store.save(store.STATE, self.state)
        return changed or bool(self.texts) or self.rows is not None


def exchange():
    """Both sides brought to the same. {changed: whether Reader has something new to show, fetch: whether there is
    something to fetch for it (a feed, a story's pictures)}"""
    os.makedirs(root(), mode=0o700, exist_ok=True)
    with store.locked():
        x = Exchange()
        fetch = bool(x.added or x.texts or set(x.items) - x.was_items)
        return {"changed": x.apply(), "fetch": fetch}


def waiting():
    """Whether Reader has something the folder hasn't yet: a sync is worth starting (config/hub/lib/live.py)."""
    with store.locked():
        x = Exchange()
        return bool(x.write or x.drop)


def ended(iid):
    """Whether the story was taken out of Saved and Read later: only then do its files go from the Hub."""
    return marks.taken_out(store.load(store.STATE, {}), iid)
