"""Maps on the page (#6020): a place found by search opens its card, which leads to no other app; one saved there is
in the desktop's Maps and the other way round; the map and the places open with the computer off, and what was changed
then reaches it once it is on again. And what the map services see: no address of the page, and nothing before Maps opens.

What it runs in: webmaps_drive.py. Services nearby and the charging points: webmapsnear_test.py.

    .github/ci/check.py --test config/companion/lib/webmaps_test.py
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webmaps_drive import HOSTS, SEARCH, MapsPage, Service  # noqa: E402

HARBOUR = {"id": "N9", "name": "Test Harbour", "kind": "Ferry terminal", "glyph": "ship", "lat": 60.16, "lng": 24.96, "address": ["Quay 1"],
           "full": ["Quay 1"], "brief": "Quay 1", "cc": "fi", "zoom": 16.5, "box": None}


DRIVE = r"""
// The tiles kept, one for each fetched to its end; over the page's loads, so not in a variable of its own
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `if (window === top) {
  const put = IDBObjectStore.prototype.put;
  IDBObjectStore.prototype.put = function (row) {
    if (this.name === "tiles") localStorage.setItem("test.tiles", JSON.stringify([...JSON.parse(localStorage.getItem("test.tiles") || "[]"), row.key]));
    return put.call(this, row);
  };
}` });
await open();
out.tile = await until(`/2 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);
out.early = await ev(`performance.getEntriesByType("resource").filter(r => /\\/maps\\/|openfreemap|photon|nominatim/.test(r.name)).length + document.querySelectorAll("iframe").length`);
await click('[data-tile="maps"]');
out.map = await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
out.marks = await marks();
out.side = await ev(`JSON.stringify([...document.querySelectorAll(".maps .af-rows .af-row")].map(r => r.querySelector("span:last-child").textContent))`);

// Found by search, its card and the ways there
await type("testik");
out.found = await until(`document.querySelectorAll(".mv-found [data-found]").length === 1`);
await shot("found");
await ev(`document.querySelector(".maps .af-find").requestSubmit()`);       // Enter: the first one
out.card = await until(`/cafe\\.example/.test(document.querySelector(".mv-card")?.textContent || "")`);
await sleep(500);       // past the typing's pause: no search of its own comes over the card
out.open = await ev(`!document.querySelector(".mv-card").hidden && document.querySelector(".mv-found").hidden`);
out.words = await text(".mv-card");
out.reads = await ev(`["h3", ".mv-top p", "div.mv-fact > span"].map(s => document.querySelector(".mv-card " + s)).every(e => !e || getComputedStyle(e).userSelect === "text")`);
out.phone = await ev(`document.querySelector('.mv-card a[href^="tel:"]')?.getAttribute("href")`);
out.site = await ev(`document.querySelector('.mv-card a[target="_blank"][href*="cafe"]')?.href`);
await sleep(500);
await shot("card");
out.acts = await ev(`JSON.stringify([...document.querySelectorAll(".mv-acts > *")].map(e => e.querySelector("span").textContent))`);

// Saved here
const save = async (name, note = "") => {
  await click('.mv-card [data-do="edit"]');
  await until(`!!document.querySelector(".mv-edit")`);
  await ev(`(() => { const f = document.querySelector(".mv-edit"); f.elements.name.value = ${JSON.stringify(name)}; f.elements.note.value = ${JSON.stringify(note)}; f.requestSubmit(); })()`);
  await until(`!document.querySelector(".mv-edit")`);
};
await save("Morning coffee", "By the window");
out.saved = await until(`/Favourite/.test(document.querySelector(".mv-card")?.textContent || "")`);
await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await told("saved");
// … and one saved at the desk meanwhile comes here by itself
out.theirs = await until(`[...document.querySelectorAll(".maps .af-rows .af-row")].some(r => /Test Harbour/.test(r.textContent))`, 20000);

// Home's new address asked for, but another place opened instead: the next search is an ordinary one
await click('.maps .af-row[data-own="0"]');
await click('[data-do="address"]');
await type("testik");
await until(`document.querySelectorAll(".mv-found [data-found]").length > 0`);
await click('.maps .af-row[data-own="1"]');
out.hint = await ev(`document.querySelector(".maps .af-find input").placeholder`);
await type("testik");
await until(`document.querySelectorAll(".mv-found [data-found]").length > 0`);
await click(".mv-found [data-found]");
out.asked = await until(`document.querySelector(".mv-card h3")?.textContent === "Morning coffee"`);
await told("asked");

// A tap on the map beside it closes the card, the next one asks what is there
await tapMap(60, -140);
out.closed = await until(`document.querySelector(".mv-card").hidden`);
await sleep(700);       // not a double tap
await tapMap(60, -140);
out.tapped = await until(`!document.querySelector(".mv-card").hidden && /Morning coffee/.test(document.querySelector(".mv-card h3").textContent)`);
out.tappedWords = await text(".mv-card");

// The computer off: the page from the app's own copy, the map and the places from the page's, a change waits
await ev(`fetch("/test/off")`);
await open();
await click('[data-tile="maps"]');
out.away = await until(`document.querySelectorAll(".mv-map .mark").length === 4`, 20000);
out.awayMarks = await marks();
await until(`!!document.querySelector('.maps .af-row[data-own]')`);
await ev(`[...document.querySelectorAll(".maps .af-row[data-own]")].find(r => /Morning coffee/.test(r.textContent)).click()`);
out.awayCard = await until(`/cafe\\.example/.test(document.querySelector(".mv-card")?.textContent || "")`);
await save("Evening tea");
out.renamed = await until(`document.querySelector(".mv-card h3")?.textContent === "Evening tea"`);
out.waiting = await ev(`JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await sleep(300);
await shot("away");
await click(".mv-light");
await sleep(500);
await shot("light");
out.trouble = await ev(`document.querySelector(".mv-say").hidden ? "" : document.querySelector(".mv-say").textContent`);
await ev(`fetch("/test/on")`);
out.sent = await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`, 40000);
await told("sent");

// Removed, and brought back
await click('.mv-card [data-do="edit"]');
await until(`!!document.querySelector(".mv-edit [data-remove]")`);
await click(".mv-edit [data-remove]");
out.removed = await until(`document.querySelectorAll(".mv-map .mark").length === 3`);
await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);
await told("removed");
await ev(`[...document.querySelectorAll(".toast button")].at(-1).click()`);
out.back = await until(`document.querySelectorAll(".mv-map .mark").length === 4 && !JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`);

// Removed again, but the answer is lost on the way, and undone before it is known whether it was done
await ev(`fetch("/test/lose")`);
await ev(`[...document.querySelectorAll(".maps .af-row[data-own]")].find(r => /Evening tea/.test(r.textContent)).click()`);
await click('.mv-card [data-do="edit"]');
await until(`!!document.querySelector(".mv-edit [data-remove]")`);
await click(".mv-edit [data-remove]");
out.unsure = await until(`JSON.parse(localStorage.getItem("nightdrive.maps")).queue[0]?.unsure`) && await until(`fetch("/test/lost").then(r => r.json()).then(r => r.lost)`, 20000);
await told("lost");
await ev(`[...document.querySelectorAll(".toast button")].at(-1).click()`);
out.shown = await until(`document.querySelectorAll(".mv-map .mark").length === 4`);
await ev(`import("/mapsdata.js").then(m => m.load())`);
out.settled = await until(`!JSON.parse(localStorage.getItem("nightdrive.maps")).queue.length`, 20000);       // its next try is in 10 s at most

// Closed, and opened again before the old map is put away
await ev(`history.back()`);
out.left = await until(`!document.querySelector(".detail.maps")`);
await click('[data-tile="maps"]');
await sleep(1200);
out.again = await until(`document.querySelectorAll(".mv-map .mark").length === 4 && !!document.querySelector(".mv-map canvas")`);
out.tiles = await ev(`localStorage.getItem("test.tiles")`);
"""


class MapsPageTest(MapsPage):
    steps = DRIVE

    def at(self, step):
        if step == "saved":
            self.desk("save", given=HARBOUR)

    def check(self, s, steps, wide):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["tile"])
        self.assertEqual(0, s["early"], "Maps' files or services asked for before Maps was opened")
        self.assertTrue(s["map"])
        self.assertEqual(["Home", "Work"], json.loads(s["marks"]))
        self.assertEqual(["Home", "Work", "New route"], json.loads(s["side"]))
        self.assertTrue(s["found"])
        self.assertTrue(s["card"])
        self.assertTrue(s["open"], "the search came over the card Enter opened")
        for words in ("Testikahvila", "Café", "Open 24 hours", "Test Street 4", "00100 Testby", "+358 1 23"):
            self.assertIn(words, s["words"])
        self.assertEqual("tel:+358123", s["phone"])
        self.assertEqual("https://cafe.example/menu", s["site"])
        self.assertEqual(["Route", "Save"], json.loads(s["acts"]), "the phone's maps app is offered on a route, not on a place (#6175)")
        self.assertTrue(s["saved"])
        usual = [("Home", ""), ("Work", "")]
        self.assertEqual([*usual, ("Morning coffee", "By the window")], steps["saved"], "the desktop's list after a save on the page")
        self.assertTrue(s["theirs"], "one saved at the desk isn't on the page")
        self.assertEqual("Search for a place or address", s["hint"])
        self.assertTrue(s["asked"])
        self.assertEqual(steps["saved"], [n for n in steps["asked"] if n[0] != "Test Harbour"])
        self.assertEqual("Example Street 1, Testby", self.desk("list", "--json")[0]["brief"], "Home was moved by an ordinary search")
        self.assertTrue(s["closed"])
        self.assertTrue(s["tapped"])
        self.assertTrue(s["away"], s["awayMarks"])
        self.assertTrue(s["awayCard"])
        self.assertTrue(s["renamed"])
        self.assertEqual(1, s["waiting"])
        self.assertEqual("", s["trouble"])
        self.assertTrue(s["sent"], "the change made with the computer off never reached it")
        self.assertEqual([*usual, ("Evening tea", ""), ("Test Harbour", "")], steps["sent"])
        self.assertTrue(s["reads"], "a place's words can be selected (#6031)")
        self.assertTrue(s["removed"])
        self.assertEqual([*usual, ("Test Harbour", "")], steps["removed"])
        self.assertTrue(s["back"])
        self.assertEqual([*usual, ("Evening tea", ""), ("Test Harbour", "")], self.names())
        self.assertTrue(s["unsure"])
        self.assertEqual([*usual, ("Test Harbour", "")], steps["lost"], "done, though the page didn't hear so")
        self.assertTrue(s["shown"] and s["settled"])
        self.assertTrue(s["left"])
        self.assertTrue(s["again"], "opened again at once, the map is gone")
        # What the services saw. The app's name for Nominatim isn't among it here: WebKit, the iOS app's, sends the User-Agent a page
        # gives, Chromium its own
        self.assertEqual(set(HOSTS[:3]), {h for h, _, _ in Service.asked}, "the charging points are asked for only once they are wanted")
        for host, path, heads in Service.asked:
            self.assertEqual("null", heads.get("Origin"), path)
            self.assertNotIn("Referer", heads)
            self.assertNotIn("Cookie", heads)
        self.assertEqual(1, sum(p.startswith("/lookup") for _, p, _ in Service.asked), "a place's details are kept")
        self.assertEqual(3, sum(h == SEARCH for h, _, _ in Service.asked), "one search for each of the three times typed")
        # Not by what the service was asked: a tile the map stopped asking for, as it moved on, is rightly asked for again (#6133)
        tiles = [t for t in json.loads(s["tiles"]) if not t.startswith("https:")]
        self.assertTrue(tiles, "no tile was kept")
        self.assertEqual(sorted(set(tiles)), sorted(tiles), "a tile was fetched again")

    def test_ipad_landscape(self):
        self.check(*self.drive(1180, 820), True)

    def test_phone(self):
        self.check(*self.drive(390, 844), False)


if __name__ == "__main__":
    unittest.main()
