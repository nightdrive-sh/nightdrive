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
                return JSON.stringify({ ready: place.live && !!map.view, lat: v.lat, lng: v.lng, zoom: v.zoom, page: win.page, light: win.light })
            }
            function go(): void { map.goTo({ lat: 65.0121, lng: 25.4651, zoom: 13.5 }, 0); win.page = 1; win.shade = "light" }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("maps")
        self.probe()

    def there(self, now):
        return (now["lat"], now["lng"], now["zoom"], now["page"], now["light"]) == (65.0121, 25.4651, 13.5, 1, True)

    rest = there        # the user's close keeps it all: a map has nothing open to leave behind


if __name__ == "__main__":
    unittest.main()
