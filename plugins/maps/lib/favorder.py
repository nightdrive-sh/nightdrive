"""The user's own order of Maps' favourites (#6065): order.json beside their files (favstore.py), { keys, updated }, which the
Hub carries as it does them (config/hub/lib/maps_rule.py). Without it, until one is first moved, they are by name.

A favourite is there by its key. A Place among them is in no file here, so it is there by a key made of its name: the name itself
isn't told to the Hub, which doesn't get the Places. A favourite that is a Place too has both, so it keeps its place in the order as either.
Keys nothing has now stay: a favourite removed comes back where it was, and one the sync hasn't brought yet has its place waiting.
"""
import hashlib
import json

import favstore as store

NAME = "order.json"
MOST = 20000        # keys: far more than anyone saves, and still a small file


def file():
    return store.root() / NAME


def ids(p):
    """The keys of one of favourites.py's list, its own first"""
    place = p.get("place")
    return ([p["key"]] if p.get("saved") else []) + (
        [hashlib.sha256(("place:" + place.strip().casefold()).encode("utf-8")).hexdigest()[:16]] if place else [])


def parse(data):
    """The order in a file's bytes, or None where they aren't one"""
    try:
        d = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("keys"), list) or len(d["keys"]) > MOST or store.moment(d.get("updated")) is None:
        return None
    if not all(isinstance(k, str) and store.KEY.fullmatch(k) for k in d["keys"]):
        return None
    return {"keys": list(dict.fromkeys(d["keys"])), "updated": d["updated"]}


def dump(d):
    return json.dumps({"keys": d["keys"], "updated": d["updated"]}, indent=0) + "\n"


def read():
    """Its keys, or None: by name"""
    try:
        d = parse(file().read_bytes())
    except OSError:
        return None
    return d["keys"] if d else None


def arrange(rows, keys):
    """rows in the order of keys, and those not in it last, the one saved first before the others. Each gets its number there
    (`order`), which tells Companion's page that the order is the user's own."""
    at = {k: i for i, k in enumerate(keys)}
    last = len(keys)
    out = sorted(rows, key=lambda p: (next((at[k] for k in ids(p) if k in at), last), p.get("created") or "", p["name"].casefold(), p["key"]))
    return [{**p, "order": i} for i, p in enumerate(out)]


def move(rows, key, after):
    """The one of that key to its place right after another's, or with after "" to the first. rows: all that have an order, as
    they are listed. Said by the neighbour, not by a number: a sync may have changed the list since it was shown."""
    moved = next(p for p in rows if p["key"] == key)
    keys = read() or []
    # What the order hasn't yet is listed last, so it goes to the end as listed; a second key of one it has, beside the first,
    # also from where it was when the two were a favourite and a Place apart
    for p in rows:
        known = next((k for k in ids(p) if k in keys), None)
        others = [k for k in ids(p) if k != known]
        keys = [k for k in keys if k not in others]
        spot = keys.index(known) + 1 if known else len(keys)
        keys[spot:spot] = others
    mine = ids(moved)
    keys = [k for k in keys if k not in mine]
    # Past both keys of one that has two, never between them
    if after:
        spot = max(keys.index(k) for k in ids(next(p for p in rows if p["key"] == after))) + 1
    else:
        spot = min((keys.index(k) for p in rows if p is not moved for k in ids(p)), default=0)
    keys[spot:spot] = mine
    store.put(file(), dump({"keys": keys[:MOST], "updated": store.now()}))


def merge(mine, theirs):
    """One order of two computers', the same whichever of them asks: the later's, with what only the older has put in after the
    one it follows there"""
    older, newer = sorted((mine, theirs), key=lambda d: (store.moment(d["updated"]), d["keys"]))
    keys, have = list(newer["keys"]), set(newer["keys"])
    before = None
    for k in older["keys"]:
        if k not in have:
            keys.insert(keys.index(before) + 1 if before else 0, k)
            have.add(k)
        before = k
    return {"keys": keys[:MOST], "updated": newer["updated"]}
