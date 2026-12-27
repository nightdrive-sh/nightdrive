#!/usr/bin/env python3
"""The Maps view's sidebar (#6065): the computer's favourites in the user's own order, a long list folded under More… as in Maps' window,
the open card's place showing all the same, and Recents five. In a headless Chromium (webmaps_drive.py); the places are made up."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webmaps_drive import MapsPage  # noqa: E402

STEPS = r"""
await open();
const recent = Array.from({ length: 8 }, (_, i) => ({ id: "R" + i, name: "Recent " + i, kind: "Café", glyph: "coffee", lat: 61, lng: 25 + i / 100, address: [], brief: "" }));
await ev(`localStorage.setItem("nightdrive.maps.recents", ${JSON.stringify(JSON.stringify(recent))})`);
await open();
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".maps .af-rows [data-own]").length > 2`);
const side = () => ev(`JSON.stringify([...document.querySelectorAll(".maps .af-rows .af-row")].map(r => r.textContent.replace(/^[^\\x20-\\x7e]+/, "")))`);
out.folded = await side();
await shot("fold");
await click('[data-fold="own"]');
out.open = await side();
await ev(`[...document.querySelectorAll(".maps .af-row[data-own]")].find(r => /Place 20/.test(r.textContent)).click()`);
await until(`!document.querySelector(".mv-card").hidden`);
await click('[data-fold="own"]');
out.picked = await side();
await shot("picked");
await click('[data-fold="late"]');
out.late = await side();
"""


class Fold(MapsPage):
    steps = STEPS

    def test_the_list(self):
        names = ["Place %02d" % i for i in range(1, 21)]
        keys = [self.desk("save", given={"id": "", "name": n, "glyph": "star", "lat": 60.17, "lng": 24.9 + i / 1000})["saved"]["key"] for i, n in enumerate(names)]
        self.desk("move", keys[2])
        names.insert(0, names.pop(2))
        s, _ = self.drive(1180, 820)
        s = {k: json.loads(v) if k in ("folded", "open", "picked", "late") else v for k, v in s.items()}
        self.assertEqual([], s["errors"])
        late = ["Recent %d" % i for i in range(8)]
        self.assertEqual(["Home", "Work", *names[:8], "More…12", "New route", *late[:5], "More…3"], s["folded"])
        self.assertEqual(["Home", "Work", *names, "Show fewer", "New route", *late[:5], "More…3"], s["open"])
        self.assertEqual(["Home", "Work", *names[:8], "Place 20", "More…11"], s["picked"][:12])
        self.assertEqual([*late, "Show fewer"], s["late"][13:])


if __name__ == "__main__":
    unittest.main()
