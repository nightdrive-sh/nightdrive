"""A stop suggested on an open route in the Maps view (#6115, protocol.md › Maps): what the page asks as what Maps' own code takes, whose
answers the page gets as they are. mapsview.py runs it; nothing is worked out here.

    POST /api/maps/suggest {kind, charges, lang, plug, at, before, after, want}      one good place and up to five others (plugins/maps/lib/suggest.py)
    POST /api/maps/chargeplan {wish}      where to charge when the car's charge doesn't last the route (chargeplan.py)
    POST /api/maps/chargeswap {wish, current, stops, seconds}      the other chargers there are for one of those (chargeswap.py), or for one the
                                     route has already: it is left out of places, and current has the `leg` it was on (#6142)

Each has the route too: {places: [{lat, lng, to}], way, hold, mode, car, now}. All it takes is in the request, the car as well (as `route` told it, with
the charge at the start), and nothing in it or in the answer is this computer's own: another that has Maps' code can answer the same (#6116).
now: one of the places is where the phone is, and nothing asked for it is kept on the disk.
"""
import json
import math

import mapsroute

COMMANDS = {"suggest": "suggest.py", "chargeplan": "chargeplan.py", "chargeswap": "chargeswap.py"}
WAYS = 3                # valhalla.py's OTHERS and the best one
MOST = 24               # stops, or points of a wish
LONG = 20000            # characters of one row, or of a wish
CAR = ("name", "usable", "use", "plug", "dc", "ac")
NUMBERS = ("at", "before", "after")


def _number(v, most=1e8):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) <= most


def _point(p):
    return isinstance(p, dict) and _number(p.get("lat"), 90) and _number(p.get("lng"), 180)


def _points(v, most=MOST):
    return isinstance(v, list) and len(v) <= most and all(map(_point, v))


def _word(v):
    return v is None or isinstance(v, str) and len(v) <= 12 and (not v or v.isalnum())


def _small(v):
    return len(json.dumps(v)) <= LONG


def _car(car):
    """The settings' values (car.py's read) of the car as a route's answer has it, with the charge and the winter it is asked with"""
    return {"car": {k: car.get(k) for k in CAR}, "carStart": car.get("start"), "carWinter": car.get("winter") or 0, "carWinterOn": bool(car.get("winter")),
            "carLeastStop": car.get("least_stop"), "carLeastEnd": car.get("least_end")}


def _wish(wish):
    return isinstance(wish, dict) and all(wish.get(k) is None or _points(wish[k]) for k in ("want", "not", "only")) and (wish.get("most") is None or _number(wish["most"], MOST))


def asked(what, body):
    """The command's one argument, or None when the request isn't one"""
    places, way, hold, car, mode = (body.get(k) for k in ("places", "way", "hold", "car", "mode"))
    if not _points(places, mapsroute.PLACES) or len(places) < 2 or not isinstance(way, int) or not 0 <= way < WAYS or hold is not None and not mapsroute._hold(hold) \
            or mode not in mapsroute.MODES or not (car is None or isinstance(car, dict)) or any(p.get("to") is not None and not _number(p["to"], 100) for p in places):
        return None
    out = {"places": [{"lat": p["lat"], "lng": p["lng"], **({"to": p["to"]} if p.get("to") is not None else {})} for p in places], "way": way, "hold": hold,
           "unkept": bool(body.get("now")), **({"values": _car(car)} if car else {})}
    if what == "suggest":
        charges, want = body.get("charges") or [], body.get("want")
        if not body.get("kind") or not _word(body["kind"]) or not all(_word(body.get(k)) for k in ("lang", "plug")) or not _points(charges) or not _small(charges) \
                or want is not None and not (_point(want) and _small(want)) or not all(body.get(k) is None or _number(body[k]) for k in NUMBERS):
            return None
        return {**out, "kind": body["kind"], "mode": mode, "charges": charges, "lang": body.get("lang") or "", "connector": body.get("plug") or "", "want": want,
                **{k: body.get(k) for k in NUMBERS}}
    wish = body.get("wish")
    if not car or mode != "car" or wish is not None and not (_wish(wish) and _small(wish)):
        return None
    out["wish"] = wish
    if what == "chargeplan":
        return out
    leg = (body.get("current") or {}).get("leg", 0) if isinstance(body.get("current"), dict) else None
    if not _point(body.get("current")) or not isinstance(leg, int) or not 0 <= leg < len(places) - 1 or not _points(body.get("stops")) or not _small(body["stops"]) or not _number(body.get("seconds")):
        return None
    return {**out, **{k: body[k] for k in ("current", "stops", "seconds")}}
