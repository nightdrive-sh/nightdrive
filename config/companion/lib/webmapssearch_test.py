"""Maps' empty search on the page (#6036): its panel ends over the field and under the map's credit, a gap at both, and scrolls inside
itself to its last row, with the keyboard up and down, on a phone and an iPad either way up; the services in two rows, the most
used first, and More… for the rest. And the icon in the middle of each mark's disc, in WebKit too, which measures it another way.

What it runs in: webmaps_drive.py, and webworking_test.py's WebKit.

    .github/ci/check.py --test config/companion/lib/webmapssearch_test.py
"""
import json
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from webhomescroll_test import WEBKITGTK  # noqa: E402
from webmaps_drive import MapsPage  # noqa: E402
from webworking_test import in_webkit  # noqa: E402

# name: (width, height, the keyboard's height, what is under the screen's edge at the foot)
SCREENS = {"phone": (390, 844, 336, 34), "phone-side": (874, 402, 292, 21), "small-side": (667, 375, 265, 0),
           "ipad": (820, 1180, 400, 20), "ipad-side": (1180, 820, 430, 20)}
SHOWN = 4               # at least so many in a phone's two rows

# In the page: where things are, with the panel scrolled to its end
LOOK = r"""
  const kinds = () => [...document.querySelectorAll(".mv-kinds [data-kind]")].filter(e => !e.hidden).map(e => e.dataset.kind);
  const look = () => {
    const $ = s => document.querySelector(".maps " + s), box = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
    const panel = $(".mv-found"), last = panel.lastElementChild;
    panel.scrollTop = 0;
    const first = box(panel.querySelector(".pill"));
    panel.scrollTop = panel.scrollHeight;
    const at = box(last), hit = document.elementFromPoint((at.l + at.r) / 2, at.b - 4);
    return { panel: box(panel), field: box($(".af-find input")), credit: box($(".mv-credit")), first, last: at, hit: last.contains(hit),
             bottom: visualViewport.height, rows: new Set([...document.querySelectorAll(".mv-kinds .pill")].filter(e => !e.hidden).map(e => e.offsetTop)).size };
  };
  // iOS's visual viewport: the part of the page that shows over the keyboard. The app's window is as low as that itself when the
  // keyboard comes up (iOS 27), and as high as the screen once turned meanwhile: lower says which
  let up = 0, less = false;
  const whole = () => document.documentElement.clientHeight;
  Object.defineProperty(window, "innerHeight", { get: () => whole() - (less ? up : 0) });
  Object.defineProperty(visualViewport, "height", { get: () => whole() - up });
  const keyboard = (px, lower = false) => { up = px; less = lower; visualViewport.dispatchEvent(new Event("resize")); };
  // How far an icon's ink is from the middle of its mask, px
  const off = async mask => {
    const im = new Image();
    im.src = mask.slice(mask.indexOf("(") + 1, -1).replace(/"/g, "");
    await im.decode();
    const c = Object.assign(document.createElement("canvas"), { width: im.width, height: im.height }), g = c.getContext("2d");
    g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data, x = [], y = [];
    for (let i = 3, n = 0; i < d.length; i += 4, n++) if (d[i] > 127) { x.push(n % c.width); y.push(Math.floor(n / c.width)); }
    const middle = v => (v.reduce((a, b) => Math.min(a, b), 1e9) + v.reduce((a, b) => Math.max(a, b), -1) + 1) / 2;
    return x.length ? Math.max(Math.abs(middle(x) - c.width / 2), Math.abs(middle(y) - c.height / 2)) * 22 / c.width : 99;
  };
"""

DRIVE = f"const SCREENS = {json.dumps(SCREENS)}, LOOK = {json.dumps(LOOK)};" + r"""
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { ${LOOK} window.test = { look, kinds, keyboard, off }; })()` });
const search = () => ev(`document.querySelector(".maps .af-find input").focus()`).then(() => until(`!!document.querySelector(".mv-found .mv-kinds")`));
const kinds = async () => JSON.parse(await ev(`JSON.stringify(test.kinds())`));
const maps = async () => {
  await open();
  await until(`/9 places/.test(document.querySelector('[data-tile="maps"] .tile-state')?.textContent || "")`);
  await click('[data-tile="maps"]');
  return until(`document.querySelectorAll(".mv-map .mark").length === 9`, 20000);
};
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: SHOTS ? 2 : 1, mobile: true });
out.map = await maps();
out.off = JSON.parse(await ev(`(async () => { const all = {}; for (const m of document.querySelectorAll(".mv-map .mark"))
  all[m.textContent.trim()] = await test.off(m.querySelector("u").style.maskImage); return JSON.stringify(all); })()`));
await ev(`import("/mapsmap.js").then(m => m.go({ lng: 24.95, lat: 60.18, zoom: 15 }))`);
await sleep(700);
await shot("marker");
await search();
out.looks = {};
for (const [name, [wide, high, keys, foot]] of Object.entries(SCREENS)) for (const up of ["", "keys", "lower"]) {
  await cmd("Emulation.setDeviceMetricsOverride", { width: wide, height: high, deviceScaleFactor: SHOTS ? 2 : 1, mobile: true });
  await cmd("Emulation.setSafeAreaInsetsOverride", { insets: { bottom: foot } });
  await ev(`test.keyboard(${up ? keys : 0}, ${up === "lower"})`);
  await sleep(250);
  const at = `${name}-${up}`;
  if (SHOTS) { await ev(`document.querySelector(".mv-found").scrollTop = 0`); await shot(at + "-first"); }
  out.looks[at] = JSON.parse(await ev(`JSON.stringify(test.look())`));
  await shot(at + "-last");
}
await cmd("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: SHOTS ? 2 : 1, mobile: true });
await ev(`test.keyboard(336)`);
await sleep(250);

// Before any use, opened, and closed with the panel
out.usual = await kinds();
await click("[data-kinds]");
await until(`test.kinds().length === 10`);
out.all = await kinds();
out.less = await text("[data-kinds]");
await ev(`document.querySelector(".mv-found").scrollTop = 0`);
await shot("opened");
await click("[data-kinds]");
out.short = await kinds();
await click("[data-kinds]");
await tapMap(190, 0);               // beside the panel: it closes
await until(`document.querySelector(".mv-found").hidden`);
await search();
out.closed = await kinds();
await click("[data-kinds]");        // left open as Maps is closed: short again when it is opened
await ev(`history.back()`);
await until(`!document.querySelector(".detail.maps")`);
await click('[data-tile="maps"]');
await until(`document.querySelectorAll(".mv-map .mark").length === 9`, 20000);
await search();
out.left = await kinds();

// Picked twice: first from then on, but not while the panel is open
const pick = async id => { await search(); await click(`[data-kind="${id}"]`); await until(`!document.querySelector(".mv-list").hidden`); await click('[data-near="close"]'); };
await pick("toilets");
await pick("toilets");
await pick("fuel");
await search();
out.used = await kinds();
await ev(`localStorage.setItem("nightdrive.maps.kinds", '{"hotel":9}'); import("/mapsdata.js").then(m => m.load())`);
await sleep(500);
await click("[data-kinds]");
await click("[data-kinds]");
out.held = await kinds();
out.kept = await ev(`Object.keys(localStorage).filter(k => /kinds/.test(k)).join()`);
await told("car");                  // an electric car is chosen on the computer
await maps();
await ev(`test.keyboard(336)`);
await until(`JSON.parse(localStorage.getItem("nightdrive.maps")).settings?.car === "ccs"`);
await search();
out.car = await kinds();
"""


class Panel:
    """What holds for the panel in every browser"""
    def check_look(self, name, s):
        panel, field, credit = s["panel"], s["field"], s["credit"]
        beside = panel["l"] >= field["r"] + 6
        over = field["t"] - panel["b"]
        if not beside and field["t"] > panel["t"]:
            self.assertGreaterEqual(over, 8, f"{name}: the panel ends over the field")
            self.assertLess(over, 20, name)
        elif not beside:
            self.assertGreaterEqual(panel["t"] - field["b"], 8, f"{name}: the panel begins under the field")
        self.assertLessEqual(panel["b"], s["bottom"] - 4, f"{name}: under the keyboard")
        self.assertLessEqual(field["b"], s["bottom"] - 6, f"{name}: under the keyboard")
        self.assertGreaterEqual(panel["b"] - panel["t"], 80 if beside else 120, f"{name}: no room to read it")
        self.assertLessEqual(s["last"]["b"], panel["b"], f"{name}: the last row is cut")
        self.assertTrue(s["hit"], f"{name}: something is over the last row")
        self.assertGreaterEqual(s["first"]["t"], panel["t"], name)
        apart = panel["r"] <= credit["l"] or credit["r"] <= panel["l"] or panel["b"] <= credit["t"] or credit["b"] <= panel["t"]
        self.assertTrue(apart, f"{name}: the panel and the credit lie on each other: {panel} {credit}")
        under = field["r"] <= credit["l"] or credit["r"] <= field["l"] or field["b"] <= credit["t"] or credit["b"] <= field["t"]
        self.assertTrue(under, f"{name}: the field and the credit lie on each other")
        self.assertLessEqual(s["rows"], 2, name)


class SearchPageTest(Panel, MapsPage):
    steps = DRIVE

    def setUp(self):
        super().setUp()
        for i in range(7):
            self.desk("save", given={"id": f"N{i + 20}", "name": f"Test Place {i}", "kind": "Library", "glyph": "library", "lat": 60.1 + i / 100, "lng": 24.8,
                                     "address": ["Quay 1"], "full": ["Quay 1"], "brief": "Quay 1", "cc": "fi", "zoom": 16.5, "box": None})

    def at(self, step):
        path = self.home / ".config/nightdrive/settings/maps.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"car": {"name": "Test Car", "usable": 60, "use": 17, "plug": "ccs", "dc": 100, "ac": 11}}))

    def test_the_panel_and_its_buttons(self):
        s = self.drive(390, 844)[0]
        self.assertEqual([], s["errors"])
        self.assertTrue(s["map"])
        self.assertEqual(9, len(s["off"]))
        for name, off in s["off"].items():
            self.assertLess(off, 0.6, f"{name}'s icon is off its disc's middle")
        for name, look in s["looks"].items():
            with self.subTest(name):
                self.check_look(name, look)
        usual = ["restaurant", "cafe", "grocery", "parking", "fuel", "pharmacy", "charging", "hotel", "atm", "toilets"]
        self.assertGreaterEqual(len(s["usual"]), SHOWN)
        self.assertEqual(usual[:len(s["usual"])], s["usual"])
        self.assertEqual((usual, "Less"), (s["all"], s["less"]))
        self.assertEqual([s["usual"]] * 3, [s["short"], s["closed"], s["left"]])
        self.assertEqual(["toilets", "fuel", "restaurant"], s["used"][:3])
        self.assertEqual(s["used"], s["held"], "the order changed while the panel was open")
        self.assertEqual("nightdrive.maps.kinds", s["kept"])
        self.assertEqual(["hotel", "charging"], s["car"][:2])


NO_NET = b"""export const request = async () => ({ status: 0, body: new ArrayBuffer(0) });"""


class Handler(server.Handler):
    """The demo's page, its map services never asked"""
    def do_GET(self):
        return self._send(200, NO_NET, "text/javascript") if self.path.split("?")[0] == "/mapsnet.js" else super().do_GET()


WEBKIT = LOOK + r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async (what, f) => { for (let i = 0; i < 100; i++) { if (f()) return; await sleep(100); } throw new Error("never came: " + what); };
  const out = { off: {}, looks: {} };
  await document.fonts.load("14px lucide");
  const { glyphText } = await import("/glyph.js"), { inkMask } = await import("/maps/ink.js"), kindList = await (await fetch("/maps/kinds.json")).json();
  // An iPhone's WebKit gives a ligature no height (iOS 27; WebKitGTK does): an icon by its name went to the upper right
  const measure = CanvasRenderingContext2D.prototype.measureText;
  CanvasRenderingContext2D.prototype.measureText = function (text) {
    const { width } = measure.call(this, text);
    return { width, actualBoundingBoxLeft: 0, actualBoundingBoxRight: width, actualBoundingBoxAscent: 0, actualBoundingBoxDescent: 0 };
  };
  // By the font's character, and by the name it has a ligature for
  for (const g of ["house", "briefcase", "star", "library", ...kindList.map(k => k.glyph)]) for (const text of [glyphText(g), g])
    out.off[`${g} ${text === g ? "by name" : ""}`] = await off(inkMask(text, { size: 14, family: '"lucide"' }, 22, 22));
  await until("the card", () => document.querySelector('[data-tile="maps"]'));
  document.querySelector('[data-tile="maps"]').click();
  await until("Maps", () => document.querySelector(".maps .af-find input"));
  await sleep(300);
  document.querySelector(".maps .af-find input").focus();
  await until("the services", () => document.querySelector(".mv-found .mv-kinds"));
  await until("the places", () => document.querySelector(".mv-found [data-own]"));
  for (const [px, lower] of [[0], [336], [336, true]]) {
    keyboard(px, lower);
    for (let i = 0; i < 3; i++) await new Promise(r => requestAnimationFrame(() => setTimeout(r)));
    out.looks[lower ? "lower" : px ? "keys" : "none"] = look();
  }
  out.kinds = kinds();
  return JSON.stringify(out);
"""


@unittest.skipUnless(WEBKITGTK, "needs WebKitGTK 6.0 and gtk4-broadwayd")
class SearchWebKitTest(Panel, unittest.TestCase):
    def test_the_panel_and_the_icons(self):
        state = server.State(True)
        handler = type("Bound", (Handler,), {"state": state})
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        handler.port = httpd.server_address[1]
        for run in (httpd.serve_forever, state.loop):
            threading.Thread(target=run, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        s = in_webkit(handler.port, WEBKIT)
        s = json.loads(s) if isinstance(s, str) else s
        for name, off in s["off"].items():
            self.assertLess(off, 0.6, f"{name}: the icon is off its disc's middle")
        for name, look in s["looks"].items():
            with self.subTest(name):
                self.check_look(name, look)
        self.assertGreaterEqual(len(s["kinds"]), SHOWN)


if __name__ == "__main__":
    unittest.main()
