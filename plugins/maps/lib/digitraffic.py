"""Finland's traffic: accidents and other announcements, and road works, from Fintraffic's open data (tie.digitraffic.fi, CC BY 4.0).
A source of traffic.py's, whose README section says what one has.

The whole country comes at once, so nobody learns where the user looks. Its wishes for clients (digitraffic.fi › Instructions): gzip,
a Digitraffic-User header that names the app and nobody, at most 60 requests a minute; its own cache is a minute old. v2 of the
service: v1's messages end on 13.4.2027."""
import gzip
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime

import areas
import fetch

BASE = (os.environ.get("MAPS_DIGITRAFFIC") or "https://tie.digitraffic.fi/api/traffic-message/v2").rstrip("/")
ID, NAME = "digitraffic", "Fintraffic"
AREA = areas.FINLAND
CREDIT = {"text": "Fintraffic / digitraffic.fi", "url": "https://www.digitraffic.fi/en/road-traffic/",
          "licence": "CC BY 4.0", "licence_url": "https://creativecommons.org/licenses/by/4.0/"}
FEEDS = {"traffic-announcements": 120, "roadworks": 900}        # 20 kB, and half a megabyte that changes a few times a day
WHOLE, KEY = True, ""

HEADERS = {"User-Agent": fetch.UA, "Digitraffic-User": "Nightdrive/Maps", "Accept-Encoding": "gzip"}
LIMIT = 50 * 1024 * 1024        # unpacked: the road works are 3 MB
SEVERITY = {"low": "low", "high": "medium", "highest": "high"}      # its high is "disruption", its highest "significant disruption"
OVER = ("ended", "retracted")
ACCIDENT = "Onnettomuus"        # the kind tells it
CLOSED = "tie on suljettu liikenteeltä"         # an announcement has only words; a road work's phases have a type
# Restrictions the service leaves out of a message's own features
SMALL = ("speed limit length", "slow moving maintenance vehicle", "detour surface paved", "detour surface gravel", "detour length", "detour gross weight limit",
         "detour curves gentle", "detour curves steep", "detour using roadways", "intermittent stops and closure effective")
# What a title says of the message itself, after the road and the towns: the kind tells it
SAYS = re.compile(r"\.\s+((?:Tietyö|Liikennetiedote|Ensitiedote|Vahvistamaton|Tilanne)\b.*)$", re.S)
UNSURE = ("preliminary accident report", "unconfirmed observation")     # of which it is worth telling


def _ask(feed):
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{BASE}/{feed}", headers=HEADERS), timeout=30) as r:
            body = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
            return json.loads(body.read(LIMIT))["features"]
    except urllib.error.HTTPError as e:
        raise fetch.Error("The traffic service is busy. Try again in a moment." if e.code == 429 else f"The traffic service returned an error ({e.code}).") from e
    except (ValueError, KeyError, TypeError) as e:
        raise fetch.Error("The traffic service sent an unexpected answer.") from e
    except (OSError, EOFError) as e:
        raise fetch.Error("Can't connect to the traffic service.") from e


def _moment(text):
    return int(datetime.fromisoformat(text).timestamp()) if text else 0


def _tidy(text):
    return " ".join((text or "").split())


def _holds(phase, now):
    t = phase.get("timeAndDuration") or {}
    return _moment(t.get("startTime")) <= now < (_moment(t.get("endTime")) or now + 1)


def _feature(f):
    """Nopeusrajoitus 50 km/h; a detour's description says it alone"""
    if f.get("description"):
        return _tidy(f["description"])
    much = f" {f['quantity']:g} {f.get('unit') or ''}".rstrip() if isinstance(f.get("quantity"), (int, float)) else ""
    return _tidy(f.get("name")) + much


def _one(p, geometry, now):
    kind, a = p.get("trafficAnnouncementType") or "", p["announcements"][0]
    title, _, says = _tidy(a.get("title")).partition(". ")
    found = SAYS.search(_tidy(a.get("title")))
    if found:
        title, says = _tidy(a["title"])[:found.start()], found[1]
    every = a.get("roadWorkPhases") or []
    phases = [h for h in every if _holds(h, now)]          # none between two: nothing is restricted then
    limits = {r.get("type") for h in phases for r in h.get("restrictions") or []}
    # Of a work in several phases they are all of its phases' together; those of the present one are in its own restrictions
    several = len(every) > 1 or every and not phases
    features = [_feature(f) for f in ([r["restriction"] for h in phases for r in h.get("restrictions") or [] if r.get("type") not in SMALL] if several else a.get("features") or [])]
    closed = "road closed" in limits if every else CLOSED in (f.lower() for f in features)
    works = list(dict.fromkeys(t for h in phases or every for w in h.get("workTypes") or [] if (t := _tidy(w.get("description")))))
    # The road and its ends, then "Tarkempi paikka: …", which alone tells where on it
    where = _tidy(((a.get("location") or {}).get("description") or "").split("Tarkempi paikka:")[-1])
    more = re.search(r"https://[^\s]+", a.get("additionalInformation") or "")
    levels = [h.get("severity") for h in phases if h.get("severity") in SEVERITY]
    t = a["timeAndDuration"]
    return {
        "id": p["situationId"],
        "kind": "accident" if "accident" in kind else "closed" if closed else "roadwork" if p.get("situationType") == "road work" else "other",
        "title": title.rstrip(". "),
        "details": "\n".join(dict.fromkeys(line for line in (says.rstrip(". ") if kind in UNSURE else "", where, ", ".join(works), ", ".join(dict.fromkeys(f for f in features if f and f != ACCIDENT)), _tidy(a.get("comment"))) if line)),
        "language": a.get("language") or "fi",
        "start": _moment(t.get("startTime")), "end": _moment(t.get("endTime")),
        "severity": SEVERITY[max(levels, key=list(SEVERITY).index)] if levels else "",
        "link": more[0].rstrip(".,") if more else "",
        "geometry": geometry}


def read(feed, box=None):
    """A feed's disturbances as traffic.py has them. One that can't be read is left out, not the others with it"""
    out, bad, now = [], 0, time.time()
    for f in _ask(feed):
        try:
            if f["properties"].get("trafficAnnouncementType") not in OVER and f["properties"]["announcements"]:
                out.append(_one(f["properties"], f["geometry"], now))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            bad += 1
    if bad and not out:
        raise fetch.Error("The traffic service sent an unexpected answer.")
    return out
