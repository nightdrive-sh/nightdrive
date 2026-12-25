"""Where this computer is (#5994), for the window's locate button (app/Here.qml) and `maps where`: read when asked, never kept.

First by the user's Places: on the Wi-Fi of one that has a centre, that is where it is. Known on this computer, and nothing is
sent. Else from GeoClue (geoclue.py), which sends the networks around to an outside service, so only once the user has
said yes (the setting locate, asked for by the window the first time).
"""
import favourites
import fetch
import geoclue
import prefs

ROUGH = 1000        # m: past it the answer is an area, not a place to put a dot on or to begin a route from


def at_place():
    """The Place whose Wi-Fi this is, or None. A network of two Places apart (eduroam) doesn't tell which, nor one that a
    Place without a centre has too"""
    rows = favourites.places.here(favourites.places.load(), favourites.places.current_wifi())
    if not all(r.get("centre") for r in rows):
        return None
    spots = [{"lat": r["centre"]["lat"], "lng": r["centre"]["lon"], "accuracy": r["centre"]["radius"], "place": r["name"], "rough": False}
             for r in rows]
    if any(favourites.metres(spots[0], s) > max(spots[0]["accuracy"], s["accuracy"]) for s in spots[1:]):
        return None
    return spots[0] if spots else None


def find(lookup=None):
    """{lat, lng, accuracy, place, rough}: place is the Place's name, "" from GeoClue. {need: "ask" | "off", service, modem} where only
    GeoClue would know and the user hasn't been asked, or said no. lookup: the answer just given, before it is on the disk"""
    spot = at_place()
    if spot:
        return spot
    may = prefs.locate() if lookup is None else lookup
    if not may:
        return {"need": "ask" if may is None else "off", "service": geoclue.service(), "modem": geoclue.modem()}
    found = geoclue.locate()
    return {**found, "accuracy": round(found["accuracy"]), "place": "", "rough": found["accuracy"] > ROUGH}


def known():
    """find() for the terminal, where a question can't be asked"""
    found = find()
    if "need" in found:
        raise fetch.Error("This Wi-Fi isn't one of your Places with an address, and Maps may not look up where you are"
                          f" (the Wi-Fi networks around, and with a modem the mobile cell, would go to {found['service']}). Allow it in Maps' settings: maps settings")
    return found
