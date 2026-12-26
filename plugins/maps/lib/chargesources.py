"""Where the charging points come from (#6072): a country's source is a module here with its name in SOURCES (README.md › Adding a source of
charging points), and all else (chargers.py, chargeplan.py, chargeswap.py, the window) knows only what known() makes of them:

  site: {lat, lng, source, stations}, the stations of one place, the strongest first
  station: {name, operator, website, phone, street, postcode, city, lat, lng, hours (as OpenStreetMap writes them), points: [[id, [[plug
   (WORDS), kW, [its tariffs' ids]] …]] …]}
  tariff: as tariff.py reads it, OCPI's elements, with the currency its source gives; states: {point: [f free, t taken, x out of order or ? not
   known, when it last changed]}

A source is read whole and kept on the disk, so nobody learns where the user looks: the places and prices anew when a day old, the
states when they are asked for and older than the source says. One that fails says so and doesn't take the others with it. What a source
hasn't isn't made up: without states they are not known, and neither is a price without its currency."""
import contextlib
import importlib
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import fetch
import kept
from areas import bounds, covered, inside, meet  # noqa: F401  covered is for those that tell of these

# Those asked, in the order their credits show. MAPS_CHARGERS names others for the tests, "" none
SOURCES = ("fintraffic",)
# The plugs, in the order a card has them: the strongest kind first
WORDS = {"mcs": "MCS", "ccs": "CCS", "chademo": "CHAdeMO", "type2": "Type 2", "socket": "Household socket", "other": "Other plug"}
TEXTS = ("name", "operator", "website", "phone", "street", "postcode", "city", "hours")
DAY = 24 * 3600                 # how old the places and prices may be
AGAIN = 600                     # after a failed try, before the next; and how old states do when new ones can't be had
SILENT = 24 * 3600              # an operator's feed with nothing new in this long is dead, and its states not known
FORMAT = 3                      # of the copies on the disk: one of another is read again at once
OLD = ("sites", "tariffs", "states")    # the copies' names before there were several sources
OVER = 0.5                      # degrees: an operator may have some over the border, or at sea. Further off is a slip
SITE = 60                       # metres: stations this near one another are one site
SLIP = "The charging data service sent an unexpected answer."


def sources():
    named = os.environ.get("MAPS_CHARGERS")
    return [importlib.import_module(n) for n in (SOURCES if named is None else named.split())]


def module(site):
    """Its source"""
    return importlib.import_module(site["source"])


def reach(source):
    """The box a source's may be in: with it a view, a card or a route finds those that are over its border too"""
    west, south, east, north = bounds(source.AREA["outline"])
    return [west - OVER, south - OVER, east + OVER, north + OVER]


def metres(a, b):
    return math.hypot((a["lng"] - b["lng"]) * 111320 * math.cos(math.radians(a["lat"])), (a["lat"] - b["lat"]) * 110574)


def around(points, far=0):
    """The box round points [lng, lat], and `far` metres more"""
    west, south, east, north = bounds(points)
    up = far / 110574
    side = up / max(0.01, math.cos(math.radians(max(abs(south), abs(north)))))
    return [west - side, south - up, east + side, north + up]


# The shape ----------------------------------------------------------------------------------------------------------------
def _own(source, name):
    """An id among those of the others: two countries may have a tariff 1"""
    return f"{source.ID}:{name}"


def _station(source, given):
    """What a source gave as a station of the shape above, or None: one operator's slip doesn't take the rest away"""
    try:
        points = []
        for point, plugs in given["points"]:
            mine = [[plug if plug in WORDS else "other", kw, [_own(source, t) for t in ids]] for plug, kw, ids in plugs if kw >= 0]
            if mine:
                points.append([_own(source, point), mine])
        lat, lng = given["lat"], given["lng"]
        if not points or not meet([lng, lat, lng, lat], reach(source)):
            return None
        return {**{k: str(given.get(k) or "") for k in TEXTS}, "lat": lat, "lng": lng, "points": points}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _tariff(given):
    """A tariff as tariff.py reads it, or None: a price is of a currency, and one that isn't told can't be"""
    try:
        money, elements = given.get("currency"), given["elements"]
        if not (isinstance(money, str) and len(money) == 3 and money.isalpha()):
            return None
        for part in (p for e in elements for p in e["priceComponents"]):
            if not isinstance(part["type"], str) or part.get("price") is not None and not math.isfinite(part["price"]):
                return None
        return {**{k: given.get(k) for k in ("type", "taxIncluded", "elements", "minPrice")}, "currency": money.upper(), "start": given.get("start") or 0, "end": given.get("end") or 0}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _most(station):
    return max(c[1] for _, plugs in station["points"] for c in plugs)


def gather(stations):
    """The stations of one place as one site, the strongest first: an operator gives each post of a yard as a station of its
    own, and two share a yard. [{lat, lng, stations}], at the strongest's own point."""
    boss, cells = list(range(len(stations))), {}

    def top(i):
        while boss[i] != i:
            boss[i] = i = boss[boss[i]]
        return i
    size = 0.0015               # degrees: over SITE both ways, as far north as there are roads
    for i, s in enumerate(stations):
        x, y = math.floor(s["lng"] / size), math.floor(s["lat"] / size)
        for near in (j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in cells.get((x + dx, y + dy), ())):
            if metres(s, stations[near]) <= SITE:
                boss[top(i)] = top(near)
        cells.setdefault((x, y), []).append(i)
    sites = {}
    for i, s in enumerate(stations):
        sites.setdefault(top(i), []).append(s)
    out = []
    for group in sites.values():
        group.sort(key=lambda s: (-_most(s), s["name"], s["lat"], s["lng"]))
        out.append({"lat": group[0]["lat"], "lng": group[0]["lng"], "stations": group})
    return out


def distil(source):
    """(sites, tariffs) from what the source gives now"""
    given, prices = source.places()
    stations = [s for s in (_station(source, g) for g in given) if s]
    if not stations:
        raise fetch.Error("No charging data is available right now.")
    used = {t for s in stations for _, plugs in s["points"] for c in plugs for t in c[2]}
    tariffs = {_own(source, name): _tariff(t) for name, t in prices.items() if _own(source, name) in used}
    return [{**s, "source": source.ID} for s in gather(stations)], {k: t for k, t in tariffs.items() if t}


# What is kept -------------------------------------------------------------------------------------------------------------
def folder():
    return fetch.folder() / "chargers"      # not beside the answers, of which fetch.py lets the oldest go


def _path(source, name):
    return folder() / f"{source.ID}-{name}.json"


def _slip(source, e):
    """An error in words for the user. A source's own slip is its own trouble, whatever it is"""
    if isinstance(e, fetch.Error):
        return e
    print(f"{source.ID}: {type(e).__name__}: {e}", file=sys.stderr)
    return fetch.Error(SLIP)


def _lately(source):
    """Whether a renewal failed within AGAIN: then what there is does, rather than a try at each question"""
    try:
        return kept.fresh(_path(source, "sites").with_suffix(".failed").stat().st_mtime, AGAIN)
    except OSError:
        return False


def _places(source, names):
    """{name: {read, name: …}} of a source's sites and tariffs: the copies while they are a day old, else both read again"""
    def copies():
        return {k: kept.read(_path(source, k), FORMAT) for k in names}
    path, d = _path(source, "sites"), copies()
    if all(d.values()) and (all(kept.fresh(c["read"], DAY) for c in d.values()) or _lately(source)):
        return d
    with kept.locked(path):
        d = copies()
        if all(d.values()) and all(kept.fresh(c["read"], DAY) for c in d.values()):
            return d
        failed = path.with_suffix(".failed")
        try:
            # A country is megabytes: with nowhere to keep it each question would have it sent again
            with contextlib.suppress(OSError):
                failed.unlink()
            try:
                failed.touch()
            except OSError as e:
                raise fetch.Error("The charging data can't be kept on this computer's disk.") from e
            new = dict(zip(("sites", "tariffs"), distil(source)))
        except Exception as e:          # noqa: BLE001
            slip = _slip(source, e)
            if not all(d.values()):
                raise slip from e
            return d
        now = time.time()
        new = {k: {"format": FORMAT, "read": now, k: v} for k, v in new.items()}
        for k in ("tariffs", "sites"):
            kept.write(_path(source, k), new[k])
        with contextlib.suppress(OSError):
            failed.unlink()
            for old in OLD:
                for end in ("json", "lock", "failed"):
                    (folder() / f"{old}.{end}").unlink(missing_ok=True)
        return {k: new[k] for k in names}


def states(source):
    """{read, states, trouble} of a source. Those of a feed that has gone silent aren't known, nor any when they can't be read: an old
    "free" is a drive for nothing"""
    if not source.STATES:
        return {"read": 0, "states": {}, "trouble": ""}
    path, trouble = _path(source, "states"), ""
    d = kept.read(path, FORMAT)
    if not (d and kept.fresh(d["read"], source.STATES)):
        with kept.locked(path):
            d = kept.read(path, FORMAT)
            if not (d and kept.fresh(d["read"], source.STATES)):
                try:
                    given, own = source.states(*((d["states"], d["own"]) if d else ({}, None)))
                    heard(source, given)            # one that can't be read isn't kept
                    d = {"format": FORMAT, "read": time.time(), "states": given, "own": own}
                    kept.write(path, d)
                except Exception as e:          # noqa: BLE001
                    trouble = str(_slip(source, e))
                    if not d or not kept.fresh(d["read"], AGAIN):
                        d = {"read": d["read"] if d else 0, "states": {}}
    return {"read": d["read"], "states": heard(source, d["states"]), "trouble": trouble}


def heard(source, given):
    """A source's states by our ids, without those of a dead feed"""
    newest = {}
    for point, (_, when) in given.items():
        feed = source.feed(point)
        newest[feed] = max(when, newest.get(feed, 0))
    dead = {feed for feed, when in newest.items() if when and time.time() - when > SILENT}      # 0: it doesn't tell when
    return {_own(source, p): ["?" if s not in ("f", "t", "x") or source.feed(p) in dead else s, when] for p, (s, when) in given.items()}


# All of them --------------------------------------------------------------------------------------------------------------
def _known(source, prices):
    try:
        d = _places(source, ("sites", "tariffs") if prices else ("sites",))
        sites, costs = d["sites"]["sites"], d.get("tariffs") or {"read": 0, "tariffs": {}}
    except fetch.Error as e:
        return {"sites": [], "states": {}, "tariffs": {}, "read": 0, "priced": 0, "trouble": "", "failed": str(e)}
    now = states(source)
    return {"sites": sites, "states": now["states"], "tariffs": costs["tariffs"], "read": now["read"], "priced": costs["read"] if costs["tariffs"] else 0, "trouble": now["trouble"], "failed": ""}


def known(box=None, prices=True):
    """What the sources whose area comes into the box [west, south, east, north] know, all of them without one: {sites, states, tariffs,
    read: when the oldest states were (0: there are none), trouble, failed: of those whose places can't be read, sources: [{id, name, area {name,
    outline, box}, credit, asked, whole, read, priced, trouble, failed}]}. fetch.Error when none of those asked can be read"""
    every = [(s, box is None or meet(box, reach(s))) for s in sources()]
    asked = [s for s, wanted in every if wanted]
    with ThreadPoolExecutor(max(1, len(asked))) as pool:
        got = dict(zip([s.ID for s in asked], pool.map(lambda s: _known(s, prices), asked)))
    failed = " ".join(dict.fromkeys(d["failed"] for d in got.values() if d["failed"]))
    if failed and all(d["failed"] for d in got.values()):
        raise fetch.Error(failed)
    out = {"sites": [], "states": {}, "tariffs": {}, "failed": failed, "read": min((d["read"] for d in got.values() if d["read"]), default=0),
           "trouble": " ".join(dict.fromkeys(t for d in got.values() for t in (d["failed"], d["trouble"]) if t)), "sources": []}
    working = [s for s in asked if not got[s.ID]["failed"]]
    for s in working:
        d, others = got[s.ID], [o.AREA["outline"] for o in working if o is not s]
        # An operator may have some over the border: they are the other country's source's to tell, where there is one
        out["sites"] += [i for i in d["sites"] if not others or inside(i["lng"], i["lat"], s.AREA["outline"]) or not any(inside(i["lng"], i["lat"], o) for o in others)]
        out["states"].update(d["states"])
        out["tariffs"].update(d["tariffs"])
    for s, wanted in every:
        d = got.get(s.ID) or {"read": 0, "priced": 0, "trouble": "", "failed": ""}
        out["sources"].append({"id": s.ID, "name": s.NAME, "area": {"name": s.AREA["name"], "outline": s.AREA["outline"], "box": reach(s)}, "credit": s.CREDIT,
                               "asked": wanted, "whole": True, "read": d["read"], "priced": d["priced"], "trouble": d["failed"] or d["trouble"], "failed": bool(d["failed"])})
    return out


def of(told, site):
    """The told source of a site"""
    return next(s for s in told if s["id"] == site["source"])
