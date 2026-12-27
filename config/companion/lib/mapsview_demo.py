"""The demo's places in the Maps view (#6020): made up, in memory, changed as plugins/maps/lib/favourites.py would, as far as the
page shows. Nothing of the computer's own is read or written."""
import hashlib
import json
import time

import mapsroute_demo
import mapssuggest_demo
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


def _stop(p, **more):
    return {**{k: p[k] for k in ("id", "name", "glyph", "kind", "lat", "lng")}, **more}


CHARGER = {"id": "", "name": "Example Charging, Lahti", "glyph": "ev-charger", "kind": "Charging point", "lat": 60.98267, "lng": 25.66151}
ROUTES = ({"key": "d" * 16, "name": "Home → Jyväskylä", "mode": "car", "pick": None, "start": 80, "winter": True, "way": {"seconds": 12000, "metres": 271000}, "created": AT, "updated": AT,
           "places": [_stop(PLACES[0]), _stop(CHARGER, charge={"to": 70, "kw": 150}, planned=True),
                      _stop({**CHARGER, "name": "Jyväskylä station", "glyph": "train-front", "kind": "Train station", "lat": 62.24147, "lng": 25.75401})]},)


AREA = [[24.5, 60.05], [25.5, 60.05], [25.5, 60.4], [24.5, 60.4]]
CREDIT = {"text": "Example Roads", "url": "https://example.com/", "licence": "Example Licence", "licence_url": "https://example.com/licence"}


def _jam(n, kind, title, details, *line, severity=""):
    """One in force now"""
    hour = int(time.time() // 3600 * 3600)
    return {"id": f"example:{n}", "source": "example", "kind": kind, "title": title, "details": details, "language": "en", "start": hour - 3600 if kind == "accident" else hour // 86400 * 86400 - 9 * 86400,
            "end": 0 if kind == "accident" else hour // 86400 * 86400 + 20 * 86400, "severity": severity, "link": "", "lines": [[list(p) for p in line]], "at": list(line[len(line) // 2])}


def _jams():
    return [
        _jam(1, "accident", "Mannerheimintie, by the Opera", "One lane is closed.", (24.9295, 60.1795), (24.9268, 60.1822), (24.9235, 60.1850), severity="medium"),
        _jam(2, "roadwork", "Mechelininkatu", "Resurfacing between 9 and 15.", (24.9195, 60.1680), (24.9178, 60.1722), (24.9160, 60.1760))]


class Demo(mapsview.Computer):
    def __init__(self):
        super().__init__()
        self.list = [dict(p) for p in PLACES]
        self.saved = {r["key"]: r for r in ROUTES}
        self.count = 0

    def places(self):
        return sorted(self.list, key=lambda p: (["home", "work", ""].index(p["which"]), p.get("order", len(self.list)), p["name"].casefold()))

    def routes(self):
        return sorted((dict(r) for r in self.saved.values()), key=lambda r: r["name"].casefold())

    def ways(self, args):
        return mapsroute_demo.ways(args, self.traffic(""))

    def stops(self, what, given):
        return mapssuggest_demo.answer(what, given)

    def keep(self, args, given):
        self.count += 1
        if args[0] == "remove":
            return {"removed": self.saved.pop(args[1], None), "all": self.routes()}
        old = self.saved.get(given.get("key"))
        if not old and "places" not in given:
            raise mapsview.Refused("This route has been removed.")
        saved = {"pick": None, "start": None, "winter": None, "way": None, "enough": None, "created": AT, **(old or {}), **given, "updated": AT}
        saved.setdefault("key", hashlib.sha256(str(self.count).encode()).hexdigest()[:16])
        self.saved[saved["key"]] = saved
        return {"saved": saved, "all": self.routes()}

    def settings(self):
        return {"power": 0, "plug": "", "car": "ccs", "imperial": False, "mode": ""}

    def traffic(self, box):
        kinds = json.loads(mapsview.TRAFFIC.with_name("traffic.json").read_text())
        return {"items": _jams(), "kinds": kinds, "covers": "Example", "sources": [
            {"id": "example", "name": "Example Roads", "area": {"name": "Example", "outline": AREA, "box": [24.5, 60.05, 25.5, 60.4]}, "credit": CREDIT, "asked": True,
             "whole": True, "trouble": "", "read": 0}]}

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
