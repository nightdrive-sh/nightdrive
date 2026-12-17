"""How much an unread article matters on the front page (New), from what Reader knows without asking anyone:

- fresh: the score halves every HALF_LIFE hours
- rare: a feed that posts once a week weighs more than one that posts fifty times a day (divided by the square root of
  its posts a day), so one busy news site doesn't bury everything else
- told by many: other feeds with the same story in the last two days (their titles share most of their words)
- yours: feeds whose articles you open often rise a little
- a picture: the front page is a picture paper, and a story with one fills a big slot well
"""
import math
from collections import Counter
import re
import time

HALF_LIFE = 12.0        # hours
WINDOW = 3 * 86400      # New looks this far back
SAME_STORY = 0.34       # the share of title words two stories have in common to be one
STOP = set("""a an the and or of to in on at for with by from is are was were be been it its this that as into over after
about new how why what who you your we our they their not no will can says said ja on ei se että kun tai sekä myös mutta
""".split())


def words(title):
    w = re.findall(r"[^\W\d_]{3,}|\d{2,}", title.lower())
    return {x for x in w if x not in STOP}


def score_all(items, read, opens, now=None):
    """{ id: score } for the unread articles of the last WINDOW, highest first when sorted."""
    now = now or time.time()
    recent = [it for it in items.values() if now - (it.get("published") or it.get("fetched", now)) < WINDOW]
    # A feed's pace: its articles a day over the last two weeks, or over the days it has been fetched if fewer (one day
    # at least): a new feed with fourteen articles from this morning posts fourteen a day, not one
    count, oldest = {}, {}
    for it in items.values():
        t = it.get("published") or 0
        if now - t < 14 * 86400:
            count[it["feed"]] = count.get(it["feed"], 0) + 1
            oldest[it["feed"]] = min(oldest.get(it["feed"], now), t)
    pace = {f: n / max(1.0, (now - oldest[f]) / 86400) for f, n in count.items()}
    total_opens = sum(opens.values()) or 1
    bags = {it["id"]: words(it.get("title", "")) for it in recent}
    feed_of = {it["id"]: it["feed"] for it in recent}
    index = {}          # word -> the stories with it, so a story is compared only with those it shares a word with
    for iid, bag in bags.items():
        for w in bag:
            index.setdefault(w, []).append(iid)
    out = {}
    for it in recent:
        if it["id"] in read:
            continue
        age = max(0.0, (now - (it.get("published") or it.get("fetched", now))) / 3600)
        s = math.pow(0.5, age / HALF_LIFE)
        per_day = max(pace.get(it["feed"], 1), 1 / 7)
        s *= 1 / math.sqrt(per_day) if per_day > 1 else 1 + 0.15 * (1 - per_day)
        mine = bags[it["id"]]
        if len(mine) >= 3:
            shared = Counter(o for w in mine for o in index[w] if feed_of[o] != it["feed"])
            same = {feed_of[o] for o, n in shared.items()
                    if len(bags[o]) >= 3 and n / min(len(mine), len(bags[o])) >= SAME_STORY}
            s *= 1 + 0.45 * min(len(same), 4)
        s *= 1 + 0.6 * opens.get(it["feed"], 0) / total_opens
        if it.get("image"):
            s *= 1.2
        out[it["id"]] = round(s, 5)
    return out
