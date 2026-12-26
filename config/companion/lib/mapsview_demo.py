"""The demo's places in the Maps view (#6020): made up, in memory, changed as plugins/maps/lib/favourites.py would, as far as the
page shows. Nothing of the computer's own is read or written."""
import hashlib

import mapsview

AT = "2026-12-01T12:00:00.000+00:00"


def _key(p):
    """As favstore.key_of, which a copy of Companion without the repo beside it hasn't"""
    return hashlib.sha256((p.get("id") or f"{p['lat']:.5f},{p['lng']:.5f}").encode()).hexdigest()[:16]


def _place(name, glyph, kind, lat, lng, *address, **more):
    p = {"id": "", "name": name, "kind": kind, "glyph": glyph, "lat": lat, "lng": lng, "address": list(address), "full": list(address),
         "brief": ", ".join(address[:1]), "cc": "fi", "zoom": 16.5, "box": None, "note": "", "saved": True, "place": "", "which": "", "words": [],
         "created": AT, "updated": AT, **more}
    return {**p, "key": p.get("key") or _key(p)}


def _usual(which, name, glyph, lat, lng, address):
    words = {"home": ["home", "koti"], "work": ["work", "työ", "työpaikka", "office"]}[which]
    return _place(name, glyph, "", lat, lng, address, key="place:" + name, saved=False, place=name, which=which, words=words)


# Public places, and two streets nobody of ours lives on
PLACES = (
    _usual("home", "Home", "house", 60.18712, 24.95068, "Esimerkkikatu 1, 00530 Helsinki"),
    _usual("work", "Work", "briefcase", 60.16952, 24.93545, "Mallikatu 2, 00100 Helsinki"),
    _place("Central Library Oodi", "library", "Library", 60.17383, 24.93817, "Töölönlahdenkatu 4", "00100 Helsinki", "Finland"),
    _place("Old Market Hall", "shopping-bag", "Marketplace", 60.16633, 24.95268, "Eteläranta 1", "00130 Helsinki", "Finland",
           note="Salmon soup by the window"),
    _place("Suomenlinna ferry", "ship", "Ferry terminal", 60.16718, 24.95421, "Kauppatori", "00170 Helsinki", "Finland"),
)


class Demo(mapsview.Computer):
    def __init__(self):
        super().__init__()
        self.list = [dict(p) for p in PLACES]
        self.count = 0

    def places(self):
        return sorted(self.list, key=lambda p: (["home", "work", ""].index(p["which"]), p["name"].casefold()))

    def settings(self):
        return {"power": 0, "plug": "", "car": "ccs", "imperial": False}

    def stamp(self):
        return str(self.count)

    def _put(self, place):
        self.list = [p for p in self.list if p["key"] != place["key"]] + [place]

    def change(self, args, given):
        what, *rest = args
        self.count += 1
        found = next((p for p in self.list if p["key"] == rest[0] or p["which"] == rest[0]), None) if rest else None
        out = {}
        if what == "save":
            given = {k: v for k, v in given.items() if k not in ("was", "whole")}
            old = next((p for p in self.list if p["key"] == given.get("key")), None)
            if not old and "lat" not in given:
                raise mapsview.Refused("This favourite has been removed.")
            saved = {**_place(given.get("name", ""), "star", "", 0, 0), **(old or {}), **given, "saved": True}
            saved["key"] = given.get("key") or _key(saved)
            self._put(saved)
            out = {"saved": saved}
        elif what == "remove":
            self.list = [p for p in self.list if p is not found]
            out = {"removed": found}
        elif what == "address":
            if found and not given.get("move"):
                raise mapsview.Refused(f"{found['name']} already has an address.")
            name, glyph = {"home": ("Home", "house"), "work": ("Work", "briefcase")}[rest[0]]
            self._put(_usual(rest[0], name, glyph, given["lat"], given["lng"], given.get("address", "")))
            out = {"undo": {"which": rest[0], "was": found}}
        elif what == "noaddress":
            self.list = [p for p in self.list if p is not found]
            out = {"undo": {"which": rest[0], "was": found}}
        elif what == "back":
            self.list = [p for p in self.list if p["which"] != given["which"]]
            if given["was"]:
                self._put(given["was"])
        return {**out, "all": self.places()}
