"""geo: links (RFC 5870, with the ?z= and ?q= that Android and most apps add)."""
import re
from urllib.parse import parse_qs

import osmplace


def read(uri):
    """{lat, lng, zoom, name} of a point, {find, lat, lng} of one with words to look up (near its own point, None
    where that is the 0,0 of a link without one), or None for what is no such link."""
    m = re.match(r"geo:([^?]*)(?:\?(.*))?$", uri.strip(), re.I | re.S)
    if not m:
        return None
    asked = parse_qs(m[2] or "")
    q = (asked.get("q") or [""])[0].strip()
    try:
        zoom = max(1.5, min(20.0, float(asked["z"][0]) - 1))       # theirs are of 256 px tiles: one more than ours
    except (KeyError, ValueError):
        zoom = 16.0
    # q=60.17,24.94(The office): a point with a name
    named = re.fullmatch(r"(.*?)\s*\((.*)\)", q, re.S)
    point = osmplace.coordinates(named[1] if named else q)
    if point:
        return {"lat": point[0], "lng": point[1], "zoom": zoom, "name": named[2].strip() if named else ""}
    at = re.fullmatch(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)(?:,-?\d+(?:\.\d+)?)?", m[1].split(";")[0])
    there = at and abs(float(at[1])) <= 90 and abs(float(at[2])) <= 180
    if q:
        near = there and (float(at[1]) or float(at[2]))
        return {"find": q, "lat": float(at[1]) if near else None, "lng": float(at[2]) if near else None}
    if there:
        return {"lat": float(at[1]), "lng": float(at[2]), "zoom": zoom, "name": ""}
    return None
