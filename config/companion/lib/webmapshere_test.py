"""Where the device is, in Maps on the page (#6022): the iOS app's answers made up (window.nightdrive.here, protocol.md › The app). The
button is there only with an app that tells it; the dot, the list by the distance from there, a rough position, a refusal; and
that it goes nowhere: not to the computer, not to the map services, nor is it kept in the page.

What it runs in: webmaps_drive.py, with tile_service.py's and charge_service.py's made-up places (plugins/maps/lib).

    .github/ci/check.py --test config/companion/lib/webmapshere_test.py
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../plugins/maps/lib")]
import charge_service  # noqa: E402
import tile_service  # noqa: E402
from webmaps_drive import CHARGING, PLACES, TILES, App, MapsPage, Service  # noqa: E402
from webmapsnear_test import fetched  # noqa: E402

LAT, LON = 60.1712345, 24.9543211           # made up, east of tile_service.py's places: "Far" is the nearest from there

DRIVE = r"""
const LAT = %s, LON = %s;
const app = version => cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const asked = window.testAsked = [];
  const here = { ask: () => new Promise(done => asked.push(done)), settings: () => { window.testSettings = true; } };
  window.nightdrive = { app: "ios", version: ${version}, device: "iPhone", settings() {}, desktop() {}, microphone() {}, awake() {}, ...(${version} >= 9 && { here }) }; })()` });
const answer = a => ev(`testAsked.shift()(${JSON.stringify(a)})`);
const press = () => click(".mv-here");
const words = re => until(`(e => !e.hidden && ${re}.test(e.innerText))(document.querySelector(".mv-where"))`);
const quiet = () => ev(`document.querySelector(".mv-where").hidden`);
const rows = () => ev(`JSON.stringify([...document.querySelectorAll(".mv-list:not([hidden]) .mn-rows .af-item")].map(r => r.innerText.replace(/\\s+/g, " ").trim()))`).then(JSON.parse);
const said = re => until(`${re}.test(document.querySelector(".mv-list:not([hidden]) .mn-said")?.textContent || "")`);
const dot = () => ev(`document.querySelectorAll(".mv-map .here").length`);
const go = (lng, lat, zoom) => ev(`import("/mapsmap.js").then(m => m.go({ lng: ${lng}, lat: ${lat}, zoom: ${zoom} }))`).then(() => sleep(1200));
const seen = () => ev(`import("/mapsmap.js").then(m => JSON.stringify(m.map.view))`).then(JSON.parse);
const maps = async () => {
  await open();
  await until(`/2 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);
  await click('[data-tile="maps"]');
  return until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
};

// An app before bridge 9
await app(8);
out.map = await maps();
out.old = await ev(`!document.querySelector(".mv-here")`);
await app(9);
await maps();
await go(24.94, 60.17, 14);
const before = await seen();

// Refused
await press();
out.looking = await until(`!!document.querySelector(".mv-here .turn")`);
await answer({ error: "denied" });
out.denied = await words(/allowed to see your location/);
out.idle = await ev(`!document.querySelector(".mv-here .turn")`);
await sleep(300);
await shot("here-denied");
await click('[data-here="settings"]');
out.settings = await ev(`window.testSettings === true`);
await click('.mv-where [data-here="close"]');
out.closed = await quiet();
await press();
await answer({ error: "off" });
out.off = await words(/Location Services are off on this iPhone/) && await ev(`!document.querySelector('[data-here="settings"]')`);
await press();
await answer({ error: "failed" });
out.failed = await words(/Try again/);

// Stopped while it looks, and a place opened meanwhile: an answer that comes after is nobody's
await press();
await press();
await answer({ lat: LAT, lon: LON, accuracy: 20, precise: true });
await sleep(300);
out.stopped = await dot() === 0 && await quiet();
await press();
await click('.maps .af-row[data-own="0"]');
await answer({ lat: LAT, lon: LON, accuracy: 20, precise: true });
await sleep(1200);
out.elsewhere = await dot() === 0 && await ev(`!document.querySelector(".mv-card").hidden`);
await click('.mv-card [data-do="close"]');
await go(24.94, 60.17, 14);

// Found with a list open: it looks there, the nearest from there first
await ev(`document.querySelector(".maps .af-find input").focus()`);
await click('.mv-found [data-kind="restaurant"]');
out.middle = await said(/by distance from the map's middle/) && await rows();
await press();
await answer({ lat: LAT, lon: LON, accuracy: 35, precise: true });
out.you = await said(/by distance from you/);
out.near = await rows();
out.dot = await dot();
out.pressed = await ev(`document.querySelector(".mv-here").getAttribute("aria-pressed")`);
out.view = await seen();
await sleep(900);
await shot("here");
out.kept = JSON.parse(await ev(`localStorage.getItem("nightdrive.maps.view")`));
out.before = before;
await click(".mv-ev");
out.charging = await said(/by distance from you/);
await click(".mv-ev");

// Found first and a kind picked then: not only those of a few streets. The dot itself isn't looked up
await press();
await answer({ lat: LAT, lon: LON, accuracy: 20, precise: true });
await sleep(1200);
out.street = (await seen()).zoom;
{
  const v = await seen(), at = JSON.parse(await ev(`import("/shared/MapMath.js").then(m => JSON.stringify(m.offset(${JSON.stringify(v)}, LON_, LAT_)))`.replace("LON_", LON).replace("LAT_", LAT)));
  await tapMap(at.x, at.y);
}
await sleep(700);
out.untapped = await ev(`document.querySelector(".mv-card").hidden`);
await ev(`document.querySelector(".maps .af-find input").focus()`);
await click('.mv-found [data-kind="restaurant"]');
out.around = await said(/4 found, by distance from you/);

// Off the map after ten minutes
await ev(`(() => { const now = Date.now; Date.now = () => now() + 11 * 60000; document.dispatchEvent(new Event("visibilitychange")); Date.now = now; })()`);
out.expired = await dot() === 0 && await ev(`document.querySelector(".mv-here").getAttribute("aria-pressed") === "false"`);

out.were = await said(/by distance from where you were/);
await click('[data-near="close"]');

// Known only roughly
await press();
await answer({ lat: LAT, lon: LON, accuracy: 4200, precise: false });
out.rough = await words(/within 5 km\. Precise Location is off/) && await dot() === 0;
await sleep(700);
await shot("here-rough");
await ev(`document.querySelector(".maps .af-find input").focus()`);
await click('.mv-found [data-kind="restaurant"]');
out.roughFrom = await said(/map's middle|too large/);

// Closed: forgotten, and Maps opens next where it was
await press();
await answer({ lat: LAT, lon: LON, accuracy: 35, precise: true });
await until(`document.querySelectorAll(".mv-map .here").length === 1`);
await sleep(700);
await ev(`history.back()`);
await until(`!document.querySelector(".detail.maps")`);
out.storage = await ev(`JSON.stringify(localStorage)`);
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 2`, 20000);
await sleep(500);
out.reopened = [await dot(), await seen()];
""" % (LAT, LON)


class Counted(App):
    """The computer, with what the page asked of it"""
    asked = []

    def do_GET(self):
        Counted.asked.append(self.path)
        return super().do_GET()

    def do_POST(self):
        Counted.asked.append(self.path)
        return super().do_POST()


class HerePageTest(MapsPage):
    steps = DRIVE

    def setUp(self):
        super().setUp()
        Counted.asked = []
        self.httpd.RequestHandlerClass = Counted
        charge, _ = charge_service.start(self)
        tiles, _ = tile_service.start(self)

        def more(host, path):
            if host == CHARGING:
                return fetched(charge + path.removeprefix("/api/charging-network/v1"))
            at = re.fullmatch(r"/planet/\w+/14/(\d+)/(\d+)\.pbf", path)
            if host == TILES and at:
                return 200, tile_service.tile(14, int(at[1]), int(at[2]))
            if host == PLACES and "%2C" in path:
                return fetched(tiles + path)
            return None
        Service.more = staticmethod(more)

    def check(self, s):
        self.assertEqual([], s["errors"])
        self.assertTrue(s["map"])
        self.assertTrue(s["old"], "a button that does nothing in an older app")
        self.assertTrue(s["looking"] and s["idle"])
        self.assertTrue(s["denied"] and s["settings"] and s["closed"])
        self.assertTrue(s["off"] and s["failed"])
        self.assertTrue(s["stopped"], "an answer after it was stopped was shown")
        self.assertTrue(s["elsewhere"], "the map was taken from the place opened meanwhile")
        self.assertNotIn("Far", s["middle"][0])
        self.assertTrue(s["you"] and s["charging"])
        self.assertIn("Far", s["near"][0], "not the nearest from the device first")
        self.assertEqual((1, "true"), (s["dot"], s["pressed"]))
        self.assertLess(abs(s["view"]["lng"] - LON), 0.02)
        for view in (s["kept"], s["reopened"][1]):
            self.assertLess(abs(view["lng"] - s["before"]["lng"]) + abs(view["lat"] - s["before"]["lat"]), 0.001, "the view that shows it was kept")
        self.assertGreater(s["street"], 15)
        self.assertTrue(s["untapped"], "a tap on the dot looked up where the user is")
        self.assertTrue(s["around"], "only the services of a few streets")
        self.assertTrue(s["expired"] and s["were"])
        self.assertTrue(s["rough"] and s["roughFrom"])
        self.assertEqual(0, s["reopened"][0])
        self.assertTrue(Counted.asked and Service.asked)
        for told in [s["storage"], *Counted.asked, *(p for _, p, _ in Service.asked)]:
            for number in ("60.171", "24.954"):         # nearer than to a hundred metres; a search says its map's middle to a kilometre
                self.assertNotIn(number, told, "where the device is was told or kept")

    def test_ipad_landscape(self):
        self.check(self.drive(1180, 820)[0])

    def test_phone(self):
        self.check(self.drive(390, 844)[0])


if __name__ == "__main__":
    unittest.main()
