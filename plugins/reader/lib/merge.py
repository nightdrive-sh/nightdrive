"""Reader's files on the Hub (#6375, config/hub/lib/reader_rule.py) and how two devices' changes of one become one file.

    feeds.json          {feeds: {id: {url, title, titled, on, at}}, order: {at, ids}}: the subscriptions
    marks/XX.json       {marks: {story: {read|saved|later: [t, at]}}}: the stories' marks, XX the id's first two letters
    opens.json          {opens: {device: {feed: n}}}: how many stories of each feed were opened on each device (rank.py)
    stories/ID.json     a story in Saved or Read later, for a device whose feed no longer has it
    texts/ID.json       {blocks, source}: its text, without its pictures, which each device fetches itself

`at` and `titled` are when something was last changed, in ms. What was taken away stays with its time (`on` false, a mark's
t 0): without it, a story made unread or a feed removed would come back from a device that still has it. Each feed and
each mark goes by itself, the latest change winning, so files merge without knowing what was agreed before, in any order
and any number of times, to the same result. A file lost on one device therefore takes nothing from the others.

Pure: bytes or documents in, the same out. None: it isn't such a file.
"""
import hashlib
import json
import re

FEEDS, OPENS = "feeds.json", "opens.json"
MARKS = re.compile(r"marks/([0-9a-f]{2})\.json")
STORY = re.compile(r"stories/([0-9a-f]{16})\.json")
TEXT = re.compile(r"texts/([0-9a-f]{16})\.json")
ID = re.compile(r"[0-9a-f]{16}")
FEED_ID = re.compile(r"[0-9a-f]{10}")
DEVICE = re.compile(r"[0-9a-f]{12}")
KEYS = ("read", "saved", "later")
DAY = 86400
# Days a change is remembered. A read mark has to outlive its story, which every device drops at 45 (store.KEEP_DAYS); the
# others are few. While a story is in Saved or Read later, all its marks stay.
KEEP = {"read": 60, "saved": 365, "later": 365}


def ours(path):
    return path in (FEEDS, OPENS) or any(p.fullmatch(path) for p in (MARKS, STORY, TEXT))


def marks_path(iid):
    return "marks/%s.json" % iid[:2]


def story_path(iid):
    return "stories/%s.json" % iid


def text_path(iid):
    return "texts/%s.json" % iid


def story_of(path):
    """The story whose stories/ or texts/ file path is, or None."""
    m = STORY.fullmatch(path) or TEXT.fullmatch(path)
    return m[1] if m else None


def dump(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e15


def _feed(fid, f):
    return (isinstance(f, dict) and all(isinstance(f.get(k), str) for k in ("url", "title"))
            and hashlib.sha1(f["url"].encode("utf-8", "replace")).hexdigest()[:10] == fid
            and isinstance(f.get("on"), bool) and number(f.get("at")) and number(f.get("titled")))


def _mark(m):
    return (isinstance(m, dict) and bool(m) and set(m) <= set(KEYS)
            and all(isinstance(v, list) and len(v) == 2 and all(map(number, v)) for v in m.values()))


def _dict(d, key, name, value):
    """Whether d[key] is a dict whose names match and whose values are good."""
    x = d.get(key)
    return isinstance(x, dict) and all(name.fullmatch(k) and value(v) for k, v in x.items())


def _good(path, d):
    if path == FEEDS:
        o = d.get("order")
        return (isinstance(d.get("feeds"), dict) and all(_feed(k, v) for k, v in d["feeds"].items())
                and isinstance(o, dict) and number(o.get("at")) and isinstance(o.get("ids"), list)
                and all(isinstance(i, str) and FEED_ID.fullmatch(i) for i in o["ids"]) and len(set(o["ids"])) == len(o["ids"]))
    if path == OPENS:
        return _dict(d, "opens", DEVICE, lambda v: isinstance(v, dict) and all(
            FEED_ID.fullmatch(k) and isinstance(n, int) and number(n) for k, n in v.items()))
    if m := MARKS.fullmatch(path):
        return _dict(d, "marks", ID, _mark) and all(i.startswith(m[1]) for i in d["marks"])
    if STORY.fullmatch(path):
        return (d.get("id") == story_of(path) and all(isinstance(d.get(k), str) for k in (
            "feed", "title", "link", "author", "summary", "picture")) and number(d.get("published"))
            and number(d.get("words")) and isinstance(d.get("partial"), bool))
    if TEXT.fullmatch(path):
        return (isinstance(d.get("source"), str) and isinstance(d.get("blocks"), list) and bool(d["blocks"])
                and all(isinstance(b, dict) and all(isinstance(v, str) for v in b.values()) and b.get("t") for b in d["blocks"]))
    return False


def parse(path, data):
    """The file's content when it is what path should hold, else None: such a file is neither sent nor taken."""
    try:
        d = json.loads(data)
        return d if isinstance(d, dict) and _good(path, d) else None
    except (ValueError, RecursionError, TypeError):
        return None


def stamp(now, *seen):
    """The `at` of a change made now (seconds): later than any seen, so a clock that is behind loses nothing done after."""
    return max([int(now * 1000)] + [int(s) + 1 for s in seen if s is not None])


# --- One feed, one mark ---

def join_feed(a, b):
    """Whether it is there and its name each by their own latest change: a feed renamed on one device and removed on
    another stays removed."""
    there = max(a, b, key=lambda f: (f["at"], f["on"]))
    named = max(a, b, key=lambda f: (f["titled"], f["title"]))
    return {"url": a["url"], "on": there["on"], "at": there["at"], "title": named["title"], "titled": named["titled"]}


def join_mark(a, b):
    """The latest change of each; at the same moment there before not."""
    return {k: max((m[k] for m in (a, b) if k in m), key=lambda v: (v[1], v[0])) for k in KEYS if k in a or k in b}


def weave(lead, other):
    """lead's order, with what only the other has put after the one it follows there."""
    out, after = list(lead), None
    for i in other:
        if i not in out:
            out.insert(out.index(after) + 1 if after in out else 0, i)
        after = i
    return out


def join_order(a, b):
    lead, other = sorted((a, b), key=lambda o: (o["at"], len(o["ids"]), o["ids"]), reverse=True)
    return {"at": lead["at"], "ids": weave(lead["ids"], other["ids"])}


def kept(mark):
    """Whether a story with these marks is in Saved or Read later."""
    return any(mark.get(k, (0, 0))[0] for k in ("saved", "later"))


def fresh(mark, now, slack=0):
    """The marks still remembered: all of a kept story's, else those changed within KEEP (less slack) days; {}: none."""
    if kept(mark):
        return mark
    return {k: v for k, v in mark.items() if now - v[1] / 1000 < (KEEP[k] - slack) * DAY}


# --- Whole documents ---

def _union(a, b, join):
    return {k: join(a[k], b[k]) if k in a and k in b else a.get(k, b.get(k)) for k in {**a, **b}}


def join(path, a, b):
    if path == FEEDS:
        return {"v": 1, "feeds": _union(a["feeds"], b["feeds"], join_feed), "order": join_order(a["order"], b["order"])}
    if path == OPENS:
        return {"v": 1, "opens": _union(a["opens"], b["opens"], lambda x, y: _union(x, y, max))}
    if MARKS.fullmatch(path):
        return {"v": 1, "marks": _union(a["marks"], b["marks"], join_mark)}
    return b        # a story or its text: either will do, so the Hub's, or two devices would keep sending theirs


def merge(path, mine, theirs):
    m, t = parse(path, mine), parse(path, theirs)
    if m is None or t is None:
        return mine if m is not None else None      # the Hub's is broken: this side's goes over it
    d = join(path, m, t)
    return theirs if d == t else mine if d == m else dump(d)
