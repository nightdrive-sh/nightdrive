"""Home and Work in Maps (#5988): the two of the user's Places (`nightdrive places`, config/hypr/scripts/places.py) that Maps asks
the addresses of. They are kept there alone, as the Place's centre and the address it was found by, so Remind, Schedule and the
phone's arrivals have the same.

Home is the Place of one of its names below, whichever the user gave it, one with a centre first. A new one gets the first name.
"""
import places

NAMES = {"home": ("home", "koti"), "work": ("work", "työ", "työpaikka", "office")}
GLYPHS = {"home": "house", "work": "briefcase"}
OWN = {"name", "wifi", "centre"}        # a Place with something else in it (a newer Nightdrive's) isn't Maps' to remove


class Refused(Exception):
    """Can't be done, said for the user"""


def which_of(name):
    """"home" or "work" when the name is one of its, else "" """
    name = " ".join(name.split()).casefold()
    return next((w for w, names in NAMES.items() if name in names), "")


def find(rows, which):
    """The Place that is home (or work), or None"""
    mine = [r for r in rows if which_of(r["name"]) == which]
    return min(mine, key=lambda r: (not r.get("centre"), NAMES[which].index(" ".join(r["name"].split()).casefold())), default=None)


def named(all_of_them, words):
    """The one of favourites.every()'s that words name: by its own name, or Home and Work by any of theirs"""
    words = " ".join(words.split()).casefold()
    return (next((p for p in all_of_them if p["name"].casefold() == words), None)
            or next((p for p in all_of_them if p["which"] and p["which"] == which_of(words)), None))


def _check(which):
    if which not in NAMES:
        raise Refused("home or work?")


def _centre(run, name, c):
    run("centre", name, repr(c["lat"]), repr(c["lon"]), *([str(c["radius"])] if c.get("radius") else []),
        "--address=" + places.address_of(c), "--json")


def give(run, which, given):
    """Its address: given {lat, lng, address, move}. run is favourites.run_places. A centre that is there already is only moved
    with move, which the window gives once the user has seen where it is now. → what back() takes"""
    _check(which)
    try:
        c = {"lat": float(given["lat"]), "lon": float(given["lng"]), "address": str(given.get("address") or "")}
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise Refused("That isn't a place on the map.") from e
    there = find(places.load(), which)
    was = (there or {}).get("centre")
    if was and not given.get("move"):
        raise Refused(f"{there['name']} has a place on the map already.")
    name = there["name"] if there else NAMES[which][0].capitalize()
    _centre(run, name, c)
    return {"name": name, "was": was, "made": there is None}


def take(run, which):
    """Its address away: the Place stays with its Wi-Fi networks, and one that has none goes whole. → what back() takes"""
    _check(which)
    there = find(places.load(), which)
    if not there or not there.get("centre"):
        raise Refused("There is no address to remove.")
    _off(run, there)
    return {"name": there["name"], "was": there["centre"], "made": False}


def _off(run, place):
    if place["wifi"] or set(place) - OWN:
        run("centre", place["name"], "none", "--json")
    else:
        run("remove", place["name"], "--json")


def back(run, undo):
    """give or take undone: only the circle, as the Place may have got a network since"""
    if undo.get("was"):
        _centre(run, undo["name"], undo["was"])
        return
    there = places.find(places.load(), undo["name"])
    if there and undo.get("made"):
        _off(run, there)
    elif there:
        run("centre", undo["name"], "none", "--json")
