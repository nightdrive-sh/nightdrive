#!/usr/bin/env python3
"""Maps opens where one left it (kit/AppPlace.qml, #5904, #5930), after a crash, a restart and the user's own close.
Offscreen and without QtWebEngine: the view is the app's own (MapView), the page only draws it."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402


class Maps(placeapp.Case):
    name = "maps"
    fields = """
            function read(): string {
                const v = map.view || {}
                return JSON.stringify({ ready: place.live && !!map.view, lat: v.lat, lng: v.lng, zoom: v.zoom, light: win.light, place: lookup.place ? lookup.place.name : "",
                                        recents: lookup.recents.map(r => r.name) })
            }
            function go(): void { map.goTo({ lat: 65.0121, lng: 25.4651, zoom: 13.5 }, 0); win.shade = "light"
                lookup.pick({ id: "", name: "Oulu", kind: "City", glyph: "map", lat: 65.0121, lng: 25.4651, address: [], zoom: 13.5, box: null }) }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("maps")
        self.probe()

    def there(self, now):
        return self.rest(now) and now["place"] == "Oulu"

    def rest(self, now):        # the user's close leaves the card, and Recents still has the place
        return (now["zoom"], now["light"], now["recents"]) == (13.5, True, ["Oulu"]) and abs(now["lat"] - 65.0121) < 0.01 \
            and abs(now["lng"] - 25.4651) < 0.05


if __name__ == "__main__":
    unittest.main()
