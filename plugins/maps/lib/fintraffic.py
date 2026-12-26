"""Finland's charging points: Fintraffic's open data (afir.digitraffic.fi, CC BY 4.0), what the operators must publish by the
EU's AFIR. Another country's is a file like this one, with the same: sites(), tariffs(), states(), COUNTRY and its
OUTLINE.

The whole country is read at once and kept on the disk, so nobody learns where the user looks: the places and prices anew
when a day old, the states when they are asked for and a minute old. A state's refresh asks only what changed since the last
one (6 kB, not 550), as the service's modifiedAfter has it. Its wishes for clients (digitraffic.fi › Instructions): gzip, and
a Digitraffic-User header that names the app and nobody."""
import contextlib
import fcntl
import gzip
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlencode

import fetch

BASE = (os.environ.get("MAPS_AFIR") or "https://afir.digitraffic.fi/api/charging-network/v1").rstrip("/")
CREDIT = {"text": "Fintraffic / digitraffic.fi, CC BY 4.0", "url": "https://www.digitraffic.fi/en/road-traffic/afir/"}
COUNTRY, ZONE = "Finland", "Europe/Helsinki"
# Round the country and its waters, (lng, lat), some kilometres outside the border: a map beyond it says the points are only here
OUTLINE = ((19.0, 60.6), (19.1, 59.9), (20.2, 59.4), (22.8, 59.55), (25.0, 59.8), (26.6, 59.95), (27.4, 60.15), (28.0, 60.5), (28.9, 60.95),
           (29.5, 61.25), (30.3, 61.75), (31.7, 62.8), (31.4, 63.2), (30.3, 63.75), (30.7, 64.2), (30.2, 64.75), (29.85, 65.0), (30.15, 65.6),
           (30.3, 65.8), (29.2, 66.85), (30.15, 67.7), (29.6, 68.05), (28.8, 68.25), (28.7, 68.8), (29.1, 68.95), (29.45, 69.5), (28.2, 70.15),
           (27.6, 70.15), (26.3, 70.0), (25.6, 69.5), (25.6, 69.0), (24.8, 68.7), (23.7, 68.9), (22.2, 69.05), (21.4, 69.4), (20.4, 69.1),
           (20.85, 68.85), (21.9, 68.45), (22.6, 68.3), (23.4, 67.95), (23.4, 67.45), (23.7, 66.8), (23.55, 66.3), (24.05, 65.8), (24.0, 65.4),
           (22.0, 64.2), (20.6, 63.4), (20.0, 62.5))
HEADERS = {"User-Agent": fetch.UA, "Digitraffic-User": "Nightdrive/Maps", "Accept-Encoding": "gzip"}
LIMIT = 200 * 1024 * 1024       # unpacked: the places are 41 MB of JSON
DAY, MINUTE = 24 * 3600, 55     # how old the places, and the states, may be
WHOLE = 3600                    # the states whole again: what is taken out of service isn't in the changes
AGAIN = 600                     # after a failed try, before the next
SILENT = 24 * 3600              # an operator's feed with nothing new in this long is dead, and its states not known
FORMAT = 2                      # of the copy on the disk: one of another is read again at once
# Feeds still in the data though their operator has given the business up. Helen's went to Plugit on 1.9.2026, which lists most
# of the same posts as its own: with both, a yard had twice its posts, half of them not known, and an old price beside the new
GONE = {"FI*HLN"}
SITE = 60                       # metres: stations this near one another are one site

PLUGS = {"IEC_62196_T2_COMBO": "ccs", "IEC_62196_T2": "type2", "CHADEMO": "chademo", "MCS": "mcs", "DOMESTIC_F": "socket"}
# free, taken, out of order or gone; the rest (UNKNOWN, PLANNED) isn't known
STATES = {"AVAILABLE": "f", "CHARGING": "t", "BLOCKED": "t", "RESERVED": "t", "OUTOFORDER": "x", "INOPERATIVE": "x", "REMOVED": "x"}
TRIAL = re.compile(r"\b(demo|test|testi)\b", re.I)     # posts of the operators' own trials, seven on 25.12.2026
WEEK = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")


def folder():
    return fetch.folder() / "chargers"      # not beside the answers, of which fetch.py lets the oldest go


def _ask(path, **params):
    url = f"{BASE}/{path}{'?' + urlencode(params) if params else ''}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=40) as r:
            body = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
            return json.loads(body.read(LIMIT))
    except urllib.error.HTTPError as e:
        raise fetch.Error("The charging data service is busy. Try again in a moment." if e.code == 429 else f"The charging data service returned an error ({e.code}).") from e
    except ValueError as e:
        raise fetch.Error("The charging data service sent an unexpected answer.") from e
    except (OSError, EOFError) as e:
        raise fetch.Error("Can't connect to the charging data service.") from e


@contextlib.contextmanager
def _locked(name):
    """One process renews at a time; the next finds it done"""
    folder().mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(folder() / f"{name}.lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _read(name):
    try:
        return json.loads((folder() / name).read_text())
    except (OSError, ValueError):
        return None


def _write(name, data):
    path = folder() / name
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    part.replace(path)


def _lately(name):
    """Whether a renewal failed within AGAIN: then what there is does, rather than a try at each question"""
    try:
        return 0 <= time.time() - (folder() / f"{name}.failed").stat().st_mtime < AGAIN
    except OSError:
        return False


def _moment(text):
    try:
        return datetime.fromisoformat(text).timestamp() if text else 0
    except ValueError:
        return 0


# The places and prices ----------------------------------------------------------------------------------------------------
def _kw(c):
    watts = c.get("maxElectricPower") or 0
    if c.get("powerType") != "DC" and watts > 43500:        # more than any AC plug gives: a slip, which its volts and amperes tell
        watts = min(watts, (c.get("maxVoltage") or 0) * (c.get("maxAmperage") or 0) * (3 if c.get("powerType") == "AC_3_PHASE" else 1))
    kw = watts / 1000
    return round(kw, 1) if kw < 10 else round(kw)


def _hours(times):
    """As OpenStreetMap writes them, which hours.py reads; "" when they aren't told"""
    if not times:
        return ""
    if times.get("twentyFourSeven"):
        return "24/7"
    days = {}
    for r in times.get("regularHours") or []:
        days.setdefault(r["weekday"], []).append(f"{r['periodBegin']}-{r['periodEnd']}")
    return "; ".join(f"{day[:2].title()} {','.join(sorted(days[day])) if day in days else 'off'}" for day in WEEK) if days else ""


def _station(f):
    p = f["properties"]
    who, address = p.get("operator") or {}, p.get("address") or {}
    details = who.get("details") or {}
    points = [[e["id"], [[PLUGS.get(c["standard"], "other"), _kw(c), c.get("tariffIds") or []] for c in e.get("connectors") or []]]
              for e in p.get("evses") or [] if e["id"][:6] not in GONE]
    lng, lat = f["geometry"]["coordinates"][:2]
    return {"name": " ".join((p.get("name") or "").split()), "operator": " ".join((details.get("name") or who.get("id") or "").split()),
            "website": details.get("website") or "", "phone": p.get("helpPhone") or "",
            "street": " ".join((address.get("street") or "").split()), "postcode": address.get("postalCode") or "", "city": (address.get("city") or "").strip(),
            "lat": lat, "lng": lng, "hours": _hours(p.get("openingTimes")), "points": [e for e in points if e[1]]}


def _most(station):
    return max(c[1] for _, plugs in station["points"] for c in plugs)


def metres(a, b):
    return math.hypot((a["lng"] - b["lng"]) * 111320 * math.cos(math.radians(a["lat"])), (a["lat"] - b["lat"]) * 110574)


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


def _renew():
    stations = []
    for f in _ask("locations/all")["features"]:
        try:
            s = _station(f)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue            # one operator's slip doesn't take the rest away
        if s["points"] and not TRIAL.search(s["name"]):
            stations.append(s)
    if not stations:
        raise fetch.Error("No charging data is available right now.")
    used = {t for s in stations for _, plugs in s["points"] for c in plugs for t in c[2]}
    tariffs = {t["id"]: {**{k: t.get(k) for k in ("type", "taxIncluded", "elements", "minPrice")}, "start": _moment(t.get("startDateTime")),
                         "end": _moment(t.get("endDateTime"))} for t in _ask("tariffs/all")["tariffs"] if t["id"] in used and t.get("currency") == "EUR"}
    now = time.time()
    _write("tariffs.json", {"format": FORMAT, "read": now, "tariffs": tariffs})
    _write("sites.json", {"format": FORMAT, "read": now, "sites": gather(stations)})


def _day_old(d):
    return not d or d.get("format") != FORMAT or not 0 <= time.time() - d["read"] < DAY


def _kept(name):
    d = _read(name)
    if _day_old(d) and not (d and _lately("sites")):
        with _locked("sites"):
            d = _read(name)
            if _day_old(d):
                try:
                    _renew()
                except (fetch.Error, OSError, KeyError, TypeError) as e:
                    if not d:
                        raise e if isinstance(e, fetch.Error) else fetch.Error("The charging data service sent an unexpected answer.") from e
                    with contextlib.suppress(OSError):
                        (folder() / "sites.failed").touch()
                d = _read(name) or d
    return d


def sites():
    """{read, sites}: all of the country, and when it was read"""
    return _kept("sites.json")


def tariffs():
    """{read, tariffs}: by their ids, what tariff.py reads"""
    return _kept("tariffs.json")


# The states ---------------------------------------------------------------------------------------------------------------
def _take(states, rows):
    for s in rows:
        states[s["evseId"]] = [STATES.get(s.get("status"), "?"), round(_moment(s.get("lastUpdatedAt")))]


def _changes(d):
    """The states with what has changed since; None when that is more than a few pages, for the whole to be read"""
    states, cursor = dict(d["states"]), None
    for _ in range(4):
        page = _ask("locations/statuses", modifiedAfter=d["at"], **({"cursor": cursor} if cursor else {}))
        _take(states, page["statuses"])
        cursor = page["pagination"].get("nextCursor")
        if not cursor:
            return {**d, "at": page["modifiedAt"], "read": time.time(), "states": states}
    return None


def _refresh(d):
    new = None
    if d and 0 <= time.time() - d["whole"] < WHOLE:
        new = _changes(d)
    if not new:
        page, states = _ask("locations/statuses/all"), {}
        _take(states, page["statuses"])
        now = time.time()
        new = {"at": page["modifiedAt"], "read": now, "whole": now, "states": states}
    _write("states.json", new)
    return new


def _minute_old(d):
    return not d or not 0 <= time.time() - d["read"] < MINUTE


def states():
    """{read, states: {point: [state, when it last changed]}, trouble}: f free, t taken, x out of order, ? not known. Those of
    a feed that has gone silent aren't known, nor any when they can't be read: an old "free" is a drive for nothing."""
    d, trouble = _read("states.json"), ""
    if _minute_old(d):
        try:
            with _locked("states"):
                d = _read("states.json")
                if _minute_old(d):
                    d = _refresh(d)
        except (fetch.Error, OSError, KeyError, TypeError, AttributeError) as e:
            trouble = str(e) if isinstance(e, fetch.Error) else "The charging data service sent an unexpected answer."
            if not d or not 0 <= time.time() - d["read"] < AGAIN:
                d = {"read": d["read"] if d else 0, "states": {}}
    newest = {}
    for point, (_, when) in d["states"].items():
        feed = point[:6]
        if when > newest.get(feed, 0):
            newest[feed] = when
    dead = {feed for feed, when in newest.items() if time.time() - when > SILENT}
    return {"read": d["read"], "trouble": trouble,
            "states": {p: ["?", s[1]] if p[:6] in dead else s for p, s in d["states"].items()} if dead else d["states"]}
