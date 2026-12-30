"""The home's tiles before their content (#6089), on a phone and an iPad: with the answers held back, each tile at a size
with content has its icon and name where they are once it comes, and a spinner; no answer for long, an answer that fails
and an empty one say so in words; the page opened again shows what it last showed at once, and yesterday's not. The
small sizes have no spinner. The demo's server in a headless Chromium (webhomeedit_test.py's). SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webhomewait_test.py
"""
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webhomeedit_test as edit  # noqa: E402

DRIVE = edit.DRIVE[:edit.DRIVE.index('await cmd("Page.navigate"')] + r"""
// The tiles' data held back, failed or emptied, as the page's own storage says (it outlives a reload)
const EMPTY = { "/api/tasks": { tasks: [], lists: [], today: "", version: "e" }, "/api/reader": { feeds: [], items: [], version: "e" },
  "/api/notes": { notes: [], folders: [], tags: [], version: "e" }, "/api/podcasts": { podcasts: [], new: [], queue: [], now: null },
  "/api/maps": { places: [] }, "/api/calendar/today": { installed: true, events: [] } };
await cmd("Page.enable");
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
  const real = window.fetch, EMPTY = ${JSON.stringify(EMPTY)}, mode = sessionStorage.getItem("mode");
  // What was kept goes as the next page begins: a slow answer to the last one wrote it again after it was taken away there
  if (sessionStorage.getItem("forget")) { sessionStorage.removeItem("forget"); ["nightdrive.home.faces", "nightdrive.home.events", "nightdrive.maps"].forEach(k => localStorage.removeItem(k)); }
  // The phone is the app with a player of its own (podcastsdata.js bridge), whose tile has other looks
  if (${+W < 600}) window.nightdrive = { version: 8, podcasts: new Proxy({}, { get: () => () => {} }) };
  const gate = new Promise(r => { window.letGo = r; });
  // tilewait.js's 12 s in 1.5: the clock goes on by them as its timer ends, however late a tile began to wait
  if (mode === "slow") { const st = setTimeout, now = Date.now; let ahead = 0; Date.now = () => now() + ahead;
    window.setTimeout = (f, ms, ...a) => ms === 12050 ? st(() => { ahead += 12000; f(); }, 1500) : st(f, ms, ...a); }
  // The computer off: its stream fails, and nothing answers
  if (mode === "off") window.EventSource = class { constructor() { this.readyState = 1; setTimeout(() => this.onerror?.(), 50); } addEventListener() {} close() {} };
  window.fetch = async (u, o) => {
    const path = String(u).split("?")[0];
    if (path === "/api/tasks/live" && mode === "late") await gate;
    if (path === "/api/tasks/live" && mode === "off") throw new TypeError("Failed to fetch");
    if (!(path in EMPTY)) return real(u, o);
    if (mode === "hold" || mode === "slow") await gate;
    if (mode === "fail" || mode === "off") throw new TypeError("Failed to fetch");
    if (mode === "empty") return new Response(JSON.stringify(EMPTY[path]), { status: 200 });
    return real(u, o);
  };
})()` });
const IDS = ["tasks", "today", "reader", "notes", "podcasts", "maps"];
const go = async (mode, clear = true) => {
  await ev(`sessionStorage.setItem("mode", ${JSON.stringify(mode)}); ${clear ? "localStorage.clear();" : ""} 1`);
  await cmd("Page.reload"); await sleep(300); await until(ready);
};
const size = async s => { await ev(`import("/homeorder.js").then(async m => { m.setOrder(${JSON.stringify(IDS)}, !${JSON.stringify(s)} ? {} : Object.fromEntries(${JSON.stringify(IDS)}.map(k => [k, ${JSON.stringify(s)}])));
  const a = await import("/api.js"); a.store.listeners.forEach(f => f(a.store.state)); })`); await sleep(400); };
// Where each tile's icon and name are in it, and what stands in the content's place
const look = () => ev(`Object.fromEntries(${JSON.stringify(IDS)}.map(id => { const t = document.querySelector('[data-tile="' + id + '"]'), r = t?.getBoundingClientRect();
  const seen = q => [...t.querySelectorAll(q)].find(e => e.getClientRects().length), at = e => { if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left - r.left), Math.round(b.top - r.top)]; };
  return [id, t && { icon: at(seen(".tf-cap svg, .tf-ic, .tf-line > .tf-pic, .tf-player > .tf-pic, .tile-ic")), name: at(seen(".tf-cap b, .tf-words small, .tf-side b, .tf-line > .tf-pic + .tf-words b, .tile-title, .tile-name")),
    spin: !!seen(".tf-spin"), words: seen(".tf-wait span, .tf-blank b, .nt-empty, .td-empty, .tf-side b + span, .tf-mid + .tf-words span")?.textContent.trim() || "",
    text: id === "tasks" ? [...t.querySelectorAll(".tf-row, .tf-cap em")].map(e => e.textContent).join("|") : "",
    rows: [...t.querySelectorAll(".tf-row, .tk-row, .td-row")].filter(e => e.getClientRects().length).length }]; }))`);
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` }); await until(ready);
out.sizes = {};
for (const s of ["2x1", "4x1", "4x2", "4x3", "4x6", null]) {
  await go("hold"); await size(s); await sleep(400);
  const one = out.sizes[s || "none"] = { before: await look() };
  await shot(`loading-${s || "none"}`);
  await ev(`window.letGo()`); await until(`!document.querySelector(".tf-spin")`, 3000); await sleep(300);
  one.after = await look();
  await shot(`content-${s || "none"}`);
}
await size("4x3");
await go("hold", false); out.again = await look(); await shot("again");
// The computer's part of Tasks comes later than the tasks: the rows stay as they were meanwhile, and stay kept
await go("late", false); await sleep(900); out.late = await look();
await go("off", false); await sleep(600); out.offKept = await look(); await shot("off-kept");
await ev(`(() => { for (const k of ["nightdrive.home.faces", "nightdrive.home.events"]) { const j = JSON.parse(localStorage.getItem(k));
  if (j.answer) j.answer.from = "2020-01-01"; else for (const f of Object.values(j)) f.day = "Wed Jan 01 2020"; localStorage.setItem(k, JSON.stringify(j)); } })()`);
await go("hold", false); await sleep(600); out.old = await look();
for (const mode of ["empty", "fail", "slow"]) {
  await go(mode); await size("4x3"); await sleep(900);
  if (mode === "slow") { await until(`!document.querySelector(".tf-spin")`); await sleep(300); }
  out[mode] = await look(); await shot(mode);
}
// (the last state stays kept, as it says which tiles there are)
await go("on"); await size("4x3");
await ev(`sessionStorage.setItem("forget", 1)`);
await go("off", false); await sleep(600); out.off = await look(); await shot("off");
await go("on"); await size("4x6");
await ev(`sessionStorage.setItem("forget", 1)`);
await go("off", false); await sleep(600); out.offLarge = await look(); await shot("off-large");
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(edit.CHROMIUM and edit.NODE, "needs Chromium and Node for a headless page")
class HomeWaitTest(unittest.TestCase):
    # Both at once, each with a browser and a server of its own
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(2) as pool:
            cls.runs = {name: pool.submit(edit.HomeEditTest.drive, *size, "move", DRIVE)
                        for name, size in {"phone": (390, 844), "ipad": (1180, 820)}.items()}

    def check(self, name):
        s, _ = self.runs[name].result()
        if os.environ.get("SHOTS"):
            print(s, file=sys.stderr)
        for size, seen in s["sizes"].items():
            for tile, before in seen["before"].items():
                after = seen["after"][tile]
                large = size != "2x1" and (size != "none" or tile in ("tasks", "today"))
                with self.subTest(size=size, tile=tile):
                    if tile != "maps" or not before["words"]:
                        self.assertEqual(before["spin"], large)
                    self.assertFalse(after["spin"])
                    if large:
                        self.assertEqual((before["icon"], before["name"]), (after["icon"], after["name"]))
        for again in ("again", "late", "offKept"):
            for tile, now in s[again].items():
                with self.subTest(again, tile=tile):
                    self.assertFalse(now["spin"])
                    self.assertEqual((now["rows"], now["text"]), tuple(s["sizes"]["4x3"]["after"][tile][k] for k in ("rows", "text")))
        for tile in ("tasks", "today", "reader", "notes"):
            with self.subTest("yesterday's", tile=tile):
                self.assertTrue(s["old"][tile]["spin"])
        for mode in ("empty", "fail", "slow"):
            for tile, now in s[mode].items():
                if mode == "fail" and tile in ("today", "maps"):
                    continue            # a lost connection isn't told by their data: "slow" has them
                with self.subTest(mode, tile=tile):
                    self.assertFalse(now["spin"])
                    self.assertEqual(now["words"] == "No answer yet", mode != "empty", now)
                    self.assertTrue(now["words"])

        for off, tile, now in [(off, *x) for off in ("off", "offLarge") for x in s[off].items()]:
            with self.subTest(off, tile=tile):
                self.assertFalse(now["spin"])
                self.assertTrue(now["words"].endswith(" is off"), now)

    def test_phone(self):
        self.check("phone")

    def test_ipad(self):
        self.check("ipad")


if __name__ == "__main__":
    unittest.main()
