"""What OpenStreetMap knows of one place, by its id or by a point on the map: Nominatim (nominatim.openstreetmap.org), a
request a second at most (fetch.get's gap). With it come the place's own tags, from which the card's details are made."""
import os
import re

import fetch
import hours
import osmplace

BASE = os.environ.get("MAPS_NOMINATIM") or "https://nominatim.openstreetmap.org"
GAP = 0 if os.environ.get("MAPS_NOMINATIM") else 1.1        # a server of one's own, or a test's, takes more
AGE = 7 * 24 * 3600
MOST = 50
ID = re.compile(r"[NWR]\d{1,15}")
MORE = {"format": "jsonv2", "addressdetails": 1, "extratags": 1}


def _first(d, *keys):
    return next((d[k] for k in keys if d.get(k)), "")


def _list(tags, *keys):
    """A tag's values, "a;b" as two, each once, whichever of its names it is under."""
    out = []
    for v in (tags.get(k) or "" for k in keys):
        out += [w.strip() for w in v.split(";") if w.strip() and w.strip() not in out]
    return out


def website(text):
    """A web address one can open, "" for anything else a tag may hold."""
    if not re.match(r"[a-z][a-z0-9+.-]*:", text, re.I) or re.match(r"[\w.-]+:\d+(/|$)", text):
        text = "https://" + text
    return text if re.fullmatch(r"https?://[^\s/?#@]+\.[^\s@/?#]+([/?#]\S*)?", text, re.I) else ""


def details(tags, cc, lat, lng):
    sites = [w for w in map(website, _list(tags, "website", "contact:website", "url")) if w]
    cuisine = ", ".join(c.replace("_", " ") for c in _list(tags, "cuisine"))
    return {
        "hours": hours.read(tags.get("opening_hours") or "", cc, lat, lng),
        "phones": _list(tags, "phone", "contact:phone", "contact:mobile")[:3],
        "website": sites[0] if sites else "",
        "email": next((e for e in _list(tags, "email", "contact:email") if re.fullmatch(r"[^\s@?&]+@[^\s@?&]+", e)), ""),
        "wheelchair": tags.get("wheelchair") if tags.get("wheelchair") in ("yes", "limited", "no") else "",
        "wifi": tags.get("internet_access") in ("wlan", "yes", "wifi"),
        "cuisine": cuisine[:1].upper() + cuisine[1:],
        "description": tags.get("description") or "",
    }


def _place(d):
    a, tags = d.get("address") or {}, d.get("extratags") or {}
    parts = {"street": _first(a, "road", "pedestrian", "footway", "square", "place"), "number": a.get("house_number"),
             "district": _first(a, "neighbourhood", "suburb", "quarter", "city_district"),
             "city": _first(a, "city", "town", "village", "hamlet", "municipality", "county"), "state": a.get("state"),
             "postcode": a.get("postcode"), "country": a.get("country"), "cc": a.get("country_code") or ""}
    key, value = d.get("category") or "", d.get("type") or ""
    s, n, w, e = map(float, d["boundingbox"])
    level = d.get("addresstype") or "" if key in ("place", "boundary", "highway") else ""
    one = osmplace.place(d.get("osm_type") or "", d.get("osm_id"), key, value, d.get("name") or "", parts,
                         float(d["lat"]), float(d["lon"]), level, tags, [w, s, e, n])
    one["details"] = details(tags, one["cc"], one["lat"], one["lng"])
    return one


def _ask(path, params, lang):
    if lang:
        params["accept-language"] = lang
    return fetch.get(BASE, path, {**MORE, **params}, AGE, GAP)


def lookup(osm_id, lang=""):
    """The place of an id ("N1378007268"), or None when it is gone from the map."""
    if not ID.fullmatch(osm_id):
        raise fetch.Error("That isn't a valid place ID.")
    found = _ask("lookup", {"osm_ids": osm_id}, lang)
    return _place(found[0]) if found else None


def many(ids, lang=""):
    """What the tags of places tell, by their ids, in one request: {id: {hours (as written), cc, street, access}}. MOST at
    once is the service's own limit; its policy is for what the user's own act asks, so never for the whole of an area."""
    found = _ask("lookup", {"osm_ids": ",".join(sorted(ids)[:MOST])}, lang) if ids else []
    out = {}
    for d in found:
        a, tags = d.get("address") or {}, d.get("extratags") or {}
        parts = {"street": _first(a, "road", "pedestrian", "footway", "square", "place"), "number": a.get("house_number"), "cc": a.get("country_code") or ""}
        out[f"{(d.get('osm_type') or ' ')[0].upper()}{d.get('osm_id')}"] = {
            "hours": tags.get("opening_hours") or "", "cc": parts["cc"], "street": osmplace.street(parts), "access": tags.get("access") or ""}
    return out


def here(lat, lng, zoom=18, lang=""):
    """What is at a point: a building or an address from close, a town or a country from afar. The place keeps the point
    asked for, not the middle of what was found. Out at sea, only the point."""
    # Nominatim's levels are those of tiles of 256 px, one more than MapLibre's zoom. Only 18 has buildings and their
    # addresses, which the map shows from 15 on
    level = 18 if zoom >= 15 else max(3, round(zoom) + 1)
    found = _ask("reverse", {"lat": f"{lat:.6f}", "lon": f"{lng:.6f}", "zoom": level}, lang)
    if not found.get("lat"):
        return osmplace.spot(lat, lng)
    return {**_place(found), "lat": lat, "lng": lng}
