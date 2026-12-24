"""Search as you type: Photon (photon.komoot.io), OpenStreetMap's names in an index made for it. Nominatim's policy
forbids asking it at each letter."""
import os

import fetch
import osmplace

BASE = os.environ.get("MAPS_PHOTON") or "https://photon.komoot.io"
AGE = 24 * 3600
# A station's doors and platforms have its name too, and would fill the list before the next place of that name
PARTS = {"subway_entrance", "train_station_entrance", "platform", "stop", "stop_position", "elevator"}
LANGS = {"de", "en", "fr"}      # it has names in these; for any other language it gives them as they are there


def _place(f):
    p, (lng, lat) = f["properties"], f["geometry"]["coordinates"]
    level = p.get("type") or ""
    if p.get("osm_key") not in ("place", "boundary", "highway"):
        level = ""              # a district's own station is no district
    parts = {"street": p.get("street"), "number": p.get("housenumber"), "district": p.get("district") or p.get("locality"),
             "city": p.get("city") or p.get("county"), "state": p.get("state"), "postcode": p.get("postcode"),
             "country": p.get("country"), "cc": (p.get("countrycode") or "").lower()}
    box = p.get("extent")       # west, north, east, south
    return osmplace.place(p.get("osm_type") or "", p.get("osm_id"), p.get("osm_key") or "", p.get("osm_value") or "", p.get("name") or "",
                          parts, lat, lng, level if level != "house" else "", box=[box[0], box[3], box[2], box[1]] if box else None)


def search(text, at=None, zoom=None, limit=8, lang=""):
    """The places a text finds, those near `at` (lat, lng) first."""
    text = " ".join(text.split())
    point = osmplace.coordinates(text)
    if point:
        return [osmplace.spot(*point)]
    if len(text) < 2:
        return []
    params = {"q": text, "limit": limit + 4}        # a few over: a street comes in many parts
    if at:
        # Rounded to about a kilometre: the bias needs no more, and the same search from the same view is then kept
        params.update(lat=round(at[0], 2), lon=round(at[1], 2), zoom=max(4, min(16, round(zoom or 12))))
    if lang in LANGS:
        params["lang"] = lang
    out, last, seen = [], [], set()
    for f in (fetch.get(BASE, "api", params, AGE).get("features") or []):
        try:
            one = _place(f)
            part = f["properties"].get("osm_value") in PARTS
        except (KeyError, TypeError, ValueError):
            continue
        same = (one["name"], one["kind"], one["brief"])
        if same not in seen:
            seen.add(same)
            (last if part else out).append(one)
    return (out + last)[:limit]
