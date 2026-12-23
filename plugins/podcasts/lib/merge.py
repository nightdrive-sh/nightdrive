"""Podcasts' files edited on two devices, made into one (the Hub's docs/podcasts.md, #5739). The Hub settles nothing: each
client merges by this rule, the iOS app in Swift, and the Hub's tests/cases/podcasts_merge.json holds both to it.

- places/ (how far an episode is, whether it was heard), now.json (what plays) and fetcher.json: the one changed last
  wins whole, by `at`. A device writes `at` later than any it has seen there (stamp), so its clock being behind loses
  nothing that was done after.
- queue.json (Up Next): the order of the side changed last. What either side added stays, what either took away goes.
- subs/: the Hub's, with the time it was first added. feeds/: the Hub's; its service has the last word anyway.

Pure: bytes in, bytes out. None: one side isn't such a file.
"""
import json
import re

QUEUE_MAX = 500
SUB = re.compile(r"subs/[0-9a-f]{16}\.json")
FEED = re.compile(r"feeds/[0-9a-f]{16}\.json")
PLACE = re.compile(r"places/[0-9a-f]{16}/[0-9a-f]{16}\.json")
ID = re.compile(r"[0-9a-f]{16}")
EPISODE = re.compile(r"[0-9a-f]{16}/[0-9a-f]{16}")
QUEUE, NOW, FETCHER = "queue.json", "now.json", "fetcher.json"
LATEST = (NOW, FETCHER)


def ours(path):
    """Whether path is a file of the collection."""
    return path in (QUEUE, NOW, FETCHER) or any(p.fullmatch(path) for p in (SUB, FEED, PLACE))


def dump(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e15


def episode(e):
    """Whether e is an episode as Up Next and now.json keep it: enough to show and play it without its feed."""
    return (isinstance(e, dict) and isinstance(e.get("id"), str) and bool(EPISODE.fullmatch(e["id"]))
            and all(isinstance(e.get(k), str) for k in ("title", "url")))


def parse(path, data):
    """The file's content when it is what path should hold, else None: such a file is neither sent nor taken."""
    try:
        d = json.loads(data)
    except (ValueError, RecursionError):
        return None
    if not isinstance(d, dict):
        return None
    if path == QUEUE:
        good = number(d.get("at")) and isinstance(d.get("items"), list) and all(map(episode, d["items"]))
    elif path == NOW:
        good = number(d.get("at")) and (d.get("episode") is None or episode(d["episode"]))
    elif path == FETCHER:
        good = number(d.get("at")) and isinstance(d.get("by"), str) and isinstance(d.get("errors", {}), dict)
    elif PLACE.fullmatch(path):
        good = (number(d.get("at")) and number(d.get("place")) and isinstance(d.get("played"), bool)
                and d.get("id") == path[len("places/"):-len(".json")])
    elif SUB.fullmatch(path):
        good = isinstance(d.get("feed"), str) and isinstance(d.get("title"), str) and number(d.get("added"))
    elif FEED.fullmatch(path):
        # An episode's id becomes a file's name (places/)
        good = (d.get("id") == path[len("feeds/"):-len(".json")]
                and isinstance(d.get("title"), str) and isinstance(d.get("episodes"), list)
                and all(isinstance(e, dict) and isinstance(e.get("id"), str) and bool(ID.fullmatch(e["id"])) and isinstance(e.get("url"), str)
                        and isinstance(e.get("title"), str) and number(e.get("published")) for e in d["episodes"]))
    else:
        good = False
    return d if good else None


def stamp(now_ms, *seen):
    """The `at` of a change made now, over files whose `at`s were seen."""
    return max([int(now_ms)] + [int(s) + 1 for s in seen if s is not None])


def later(mine, theirs):
    """The one changed last. At the same moment: heard before not heard, then the further one, then the Hub's, so that
    every device picks the same."""
    def rank(d):
        return d["at"], bool(d.get("played")), d.get("place", 0)
    return mine if rank(mine) > rank(theirs) else theirs


def queue(base, mine, theirs):
    """base: the version both last agreed on, or None (then nothing counts as taken away)."""
    lead, other = (mine, theirs) if mine["at"] > theirs["at"] else (theirs, mine)
    was = {e["id"] for e in (base or {}).get("items", [])}
    has = {e["id"] for e in other["items"]}
    out, ids = [], set()
    for e in lead["items"]:
        if e["id"] not in ids and (e["id"] in has or e["id"] not in was):
            out.append(e)
            ids.add(e["id"])
    in_lead = {e["id"] for e in lead["items"]}
    after = None                    # the episode before it in the other's order that is here too
    for e in other["items"]:
        if e["id"] not in ids and e["id"] not in was and e["id"] not in in_lead:
            at = next((i + 1 for i, x in enumerate(out) if x["id"] == after), 0)
            out.insert(at, e)
            ids.add(e["id"])
        if e["id"] in ids:
            after = e["id"]
    return {**other, **lead, "items": out[:QUEUE_MAX]}


def merge(path, base, mine, theirs):
    m, t = parse(path, mine), parse(path, theirs)
    if m is None or t is None:
        return mine if m is not None else None      # the Hub's is broken: this side's goes over it
    if path in LATEST or PLACE.fullmatch(path):
        d = later(m, t)
    elif path == QUEUE:
        d = queue(parse(path, base) if base is not None else None, m, t)
    elif SUB.fullmatch(path):
        d = {**m, **t, "added": min(m["added"], t["added"])}
    else:
        d = t
    return theirs if d == t else mine if d == m else dump(d)
