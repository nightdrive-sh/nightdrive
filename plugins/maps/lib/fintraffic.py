"""Finland's charging points: Fintraffic's open data (afir.digitraffic.fi, CC BY 4.0), what the operators must publish by the
EU's AFIR. A source of chargesources.py's.

A state's refresh asks only what changed since the last one (6 kB, not 550), as the service's modifiedAfter has it. Its wishes for
clients (digitraffic.fi › Instructions): gzip, and a Digitraffic-User header that names the app and nobody."""
import gzip
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlencode

import areas
import fetch

BASE = (os.environ.get("MAPS_AFIR") or "https://afir.digitraffic.fi/api/charging-network/v1").rstrip("/")
ID, NAME = "fintraffic", "Fintraffic"
AREA = areas.FINLAND
CREDIT = {"text": "Fintraffic / digitraffic.fi", "url": "https://www.digitraffic.fi/en/road-traffic/afir/",
          "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/"}
KEY = ""
STATES = 55                     # s: how old the states may be
HEADERS = {"User-Agent": fetch.UA, "Digitraffic-User": "Nightdrive/Maps", "Accept-Encoding": "gzip"}
LIMIT = 200 * 1024 * 1024       # unpacked: the places are 41 MB of JSON
WHOLE = 3600                    # the states whole again: what is taken out of service isn't in the changes
# Feeds still in the data though their operator has given the business up. Helen's went to Plugit on 1.9.2026, which lists most
# of the same posts as its own: with both, a yard had twice its posts, half of them not known, and an old price beside the new
GONE = {"FI*HLN"}

PLUGS = {"IEC_62196_T2_COMBO": "ccs", "IEC_62196_T2": "type2", "CHADEMO": "chademo", "MCS": "mcs", "DOMESTIC_F": "socket"}
# free, taken, out of order or gone; the rest (UNKNOWN, PLANNED) isn't known
MEANS = {"AVAILABLE": "f", "CHARGING": "t", "BLOCKED": "t", "RESERVED": "t", "OUTOFORDER": "x", "INOPERATIVE": "x", "REMOVED": "x"}
TRIAL = re.compile(r"\b(demo|test|testi)\b", re.I)     # posts of the operators' own trials, seven on 25.12.2026
WEEK = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")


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
            "lat": lat, "lng": lng, "hours": _hours(p.get("openingTimes")), "points": points}


def places():
    """([stations], {tariff's id: tariff})"""
    stations = []
    for f in _ask("locations/all")["features"]:
        try:
            s = _station(f)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue            # one operator's slip doesn't take the rest away
        if not TRIAL.search(s["name"]):
            stations.append(s)
    return stations, {t["id"]: {**t, "start": _moment(t.get("startDateTime")), "end": _moment(t.get("endDateTime"))} for t in _ask("tariffs/all")["tariffs"]}


# The states ---------------------------------------------------------------------------------------------------------------
def feed(point):
    """The operator a state comes by"""
    return point[:6]


def _take(states, rows):
    for s in rows:
        states[s["evseId"]] = [MEANS.get(s.get("status"), "?"), round(_moment(s.get("lastUpdatedAt")))]


def _changes(states, since):
    """The states with what has changed since, and when that was; None when it is more than a few pages, for the whole to be read"""
    states, cursor = dict(states), None
    for _ in range(4):
        page = _ask("locations/statuses", modifiedAfter=since, **({"cursor": cursor} if cursor else {}))
        _take(states, page["statuses"])
        cursor = page["pagination"].get("nextCursor")
        if not cursor:
            return states, page["modifiedAt"]
    return None


def states(last, own):
    """Those now, from the last ones, and what is wanted back the next time: when they were changed by the service's clock, and when they were
    last read whole"""
    if own and 0 <= time.time() - own["whole"] < WHOLE:
        found = _changes(last, own["at"])
        if found:
            return found[0], {**own, "at": found[1]}
    page, new = _ask("locations/statuses/all"), {}
    _take(new, page["statuses"])
    return new, {"at": page["modifiedAt"], "whole": time.time()}
