"""The home's tiles resized by the handle on their corner (#5960), on a phone and an iPad: before one is, the home is as it
was; Reader's corner dragged snaps it to 4×2 with its headlines in it and the others around it, none over another; Done
and a reload leave it so. Sessions has nothing more to show and stops at 2×1, an order without sizes keeps them, and a tap
on a handle changes nothing. Music and Notes at their largest, Reader as its icon alone. Tasks and Today made
smaller, both among the others then, and a cover that didn't come asked for again. The demo's server in a headless
Chromium with touch, one at a time (webhomeedit_test.py's). SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webhomesize_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webhomeedit_test as edit  # noqa: E402

START = edit.DRIVE[:edit.DRIVE.index("// A finger that moves at once")] + r"""
const tile = i => `document.querySelector('[data-tile="${i}"]')`;
const box = i => ev(`(() => { const e = ${tile(i)}; return { x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight, at: e.dataset.at }; })()`);
// How much any two tiles are over each other, and the furthest one is past the home's side
const over = () => ev(`(() => { const b = [...document.querySelectorAll("section.home .tile")].map(e => ({ x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight }));
  let n = 0; b.forEach((p, i) => b.slice(i + 1).forEach(q => { if (p.x + p.w > q.x + 1 && q.x + q.w > p.x + 1 && p.y + p.h > q.y + 1 && q.y + q.h > p.y + 1) n++; })); return n; })()`);
const handle = i => ev(`(() => { const e = ${tile(i)}; e.scrollIntoView({ block: "center" }); const r = e.querySelector(".tile-handle").getBoundingClientRect();
  return { x: r.left + 22, y: r.top + 22 }; })()`);
// Held at an edge a tile takes the next size every 600 ms (homesize.js), and a slow machine looked at it only after one more.
// So the page's clock stands still while it is pulled, or from when the size it waits for has come
const stopClock = (i, want) => ev(`(() => { const p = performance, now = p.now.bind(p), e = ${tile(i)}; let at = null;
  p.now = () => at ?? now();
  const o = new MutationObserver(() => { if (at === null && e.dataset.at >= "${want}") at = now(); });
  if (${!!want}) o.observe(e, { attributes: true, attributeFilter: ["data-at"] }); else at = now();
  window.goOn = () => { o.disconnect(); delete p.now; }; })()`);
// Its corner taken to where the size's would be, by so many px across and down, as
// far as the screen goes: held there, the home scrolls the size it has into view
const pull = async (i, dx, dy, name, want, slow = 12) => {
  const p = await handle(i); await sleep(150);
  await stopClock(i, want);
  await touch("touchStart", p.x, p.y);
  await glide(p, { x: Math.min(p.x + dx, W - 2), y: Math.min(p.y + dy, H - 12) }, slow);
  // Low on the screen it is held down at its edge until the size comes
  if (want) await until(`${tile(i)}.dataset.at >= "${want}"`, 3000);
  await sleep(want ? 120 : 350);
  const got = { ...(await box(i)), over: await over() };
  // (a picture takes as long as the wait for the next size there)
  if (name && p.y + dy < H - 45) await shot(name);
  await touch("touchEnd"); await ev(`goOn()`); await sleep(400);
  return got;
};
const hold = async i => { const p = await mid(i); await sleep(150); await touch("touchStart", p.x, p.y); await sleep(700); await touch("touchEnd"); await sleep(450); };
const done = async () => {
  const p = await ev(`(() => { const r = document.querySelector(".arrange-done").getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(500); };
const reload = async () => { await ev(`localStorage.clear()`); await cmd("Page.reload"); await sleep(300); await until(ready); await sleep(900); };
const wide = +W > 600;
"""
END = """
console.log(JSON.stringify(out));
process.exit(0);
"""

LOW = START + r"""
out.sized0 = await ev(`document.querySelector("section.home").matches(".sized") || !!document.querySelector("[data-at]")`);
out.hidden = await ev(`getComputedStyle(${tile("reader")}.querySelector(".tile-handle")).display`);
await hold("reader");
let p = await handle("reader");
await touch("touchStart", p.x, p.y); await sleep(100); await touch("touchEnd"); await sleep(300);
out.tap = await ev(`document.querySelector("section.home").matches(".sized")`);
out.still = await ev(arranging);
// ... nor does one moved a little and let go near the size it had
p = await handle("reader");
await touch("touchStart", p.x, p.y); await glide(p, { x: p.x + 7, y: p.y + 3 }, 3); await sleep(100); await touch("touchEnd"); await sleep(400);
out.wobble = await ev(`[document.querySelector("section.home").matches(".sized"), localStorage.getItem("nightdrive.home.order")]`);
const b = await box("reader"), low = async () => (await box("inbox")).h;
out.low = [await low()];
out.dragged = await pull("reader", wide ? 176 - (b.w - 160) : b.w, 96, "resizing", 3);
out.dropped = { ...(await box("reader")), over: await over(), order: await ev(seen) };
out.low.push(await low());
out.rows = await ev(`[...${tile("reader")}.querySelectorAll(".tf-row b")].map(e => e.textContent)`);
out.clean = await ev(`[...document.querySelectorAll("section.home .tile")].every(e => !e.style.margin && !e.matches(".sizing, .landing"))
  && !document.querySelector("section.home").style.paddingBottom`);
await done();
out.ended = !(await ev(arranging));
await reload();
await ev(`${tile("reader")}.scrollIntoView({ block: "center" })`); await sleep(200);
out.reloaded = { ...(await box("reader")), over: await over(), order: await ev(seen) };
await shot("sized");
out.home = await ev(`import("/api.js").then(m => m.store.state.home)`);
// One with nothing more to show gives a little and stays 2×1
await hold("sessions");
out.stops = await pull("sessions", 250, 180);
out.stopped = await box("sessions");
// An order alone doesn't send the sizes this page has, which may be old
out.alone = await ev(`import("/homeorder.js").then(m => { m.setOrder(m.order()); return localStorage.getItem("nightdrive.home.order"); })`);
// What comes next is asked for again when it didn't come
await cmd("Network.enable"); await cmd("Network.setBlockedURLs", { urls: ["*/api/deck/playing*"] });
// Straight down, a narrow one widens by itself
out.down = await pull("notes", 0, 190, "", 4);
out.music = await pull("deck", 0, 185, "", 4);
await cmd("Network.setBlockedURLs", { urls: [] });
await done();
await until(`${tile("deck")}.querySelectorAll(".tf-row").length`, 9000);
out.excerpts = await ev(`[...${tile("notes")}.querySelectorAll(".tf-row span")].filter(e => e.textContent).length`);
out.next = await ev(`${tile("deck")}.querySelectorAll(".tf-row").length`);
await shot("large");
out.over = await over();
// Each size of each, for the pictures; nothing runs out of its tile sideways
const kinds = ["tasks", "today", "deck", "reader", "notes", "podcasts"];
out.spills = [];
for (const [n, size] of [["icons", "1x1"], ["small", "2x1"], ["line", "4x1"], ["list", "4x2"], ["most", "4x3"], ["whole", "4x6"]]) {
  await ev(`import("/homeorder.js").then(m => { m.setOrder(${JSON.stringify(kinds)}, ${JSON.stringify(Object.fromEntries(kinds.map(k => [k, size])))});
    return import("/api.js"); }).then(m => m.store.listeners.forEach(f => f(m.store.state)))`);
  await sleep(250);
  await ev(`${tile("tasks")}.scrollIntoView({ block: "start" })`); await sleep(100);
  out.spills.push(...await ev(`[...document.querySelectorAll(".sized .tile.low")].flatMap(t => { const r = t.getBoundingClientRect();
    return [...t.querySelectorAll(":scope > :not(.tile-handle), .tf-row, .tf-cap, .tf-sec, .tf-head, .tf-btn, .dk-btn, .dk-bar")].filter(e => { const c = e.getBoundingClientRect();
      return c.width && (c.right > r.right + 1 || c.left < r.left - 1 || c.bottom > r.bottom + 1 || c.top < r.top - 1); }).map(e => t.dataset.tile + " ${size} " + e.className); })`));
  await shot(n);
}
// An order alone, as a page from before there were sizes sends it, leaves them
out.old = await ev(`fetch("/api/home/${wide ? "pad" : "phone"}", { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" },
  body: JSON.stringify({ order: ["tasks", "today", "notes", "deck"] }) }).then(r => r.ok)`);
await sleep(300);
""" + END

# Tasks and Today, the tall ones
TALL = START + r"""
// The right column's: its handle is on the right too, and pulled to the edge it widens to the left
const sizes = (order, given) => ev(`import("/homeorder.js").then(m => { m.setOrder(${JSON.stringify(order)}, ${JSON.stringify(given)}); return import("/api.js"); }).then(m => m.store.listeners.forEach(f => f(m.store.state)))`);
const four = ["tasks", "today", "deck", "reader"];
await sizes(four, Object.fromEntries(four.map(k => [k, "2x1"]))); await sleep(400);
await hold("reader");
out.right = [await box("reader"), await pull("reader", 26, 0, "right"), await box("reader")];
out.corners = await ev(`[...document.querySelectorAll("section.home .tile")].every(e => { const h = e.querySelector(".tile-handle"); return h.offsetLeft > e.offsetWidth / 2 && h.offsetTop > 0; })`);
await done();
if (!wide) {
  // An icon in the last column gets no room to pull twice: held at the edge it takes the next width, and the next
  await sizes(["tasks", "today", "reader"], { tasks: "2x1", today: "1x1", reader: "1x1" }); await sleep(400);
  await hold("reader");
  out.icon = [await box("reader"), await pull("reader", 26, 0, "", 2)];
  await done();
}
// Tasks made lower: it and Today are among the others then, and an unsized home has them over those as before
await ev(`import("/homeorder.js").then(m => { m.setOrder(["today", "tasks", "deck"], {}); return import("/api.js"); }).then(m => m.store.listeners.forEach(f => f(m.store.state)))`);
await sleep(400);
if (!wide) {
  // The upper one so high that its size is a row more than it took: it stays the upper one
  await ev(`${tile("today")}.style.cssText = "height: 384px; min-height: 0; max-height: none"`);
  await hold("tasks"); await pull("tasks", 0, -120);
  await done();
  out.upper = await ev(`import("/homeorder.js").then(m => [...m.order().slice(0, 2), ...Object.keys(m.sizes()).sort()].join(" "))`);
  await ev(`${tile("today")}.style.cssText = ""; import("/homeorder.js").then(m => { m.setOrder(["today", "tasks", "deck"], {}); return import("/api.js"); }).then(m => m.store.listeners.forEach(f => f(m.store.state)))`);
  await sleep(400);
}
out.tall0 = [await box("tasks"), await box("today")];
await hold("tasks");
out.tall = await pull("tasks", 0, -(out.tall0[0].h - 144));
out.talls = [await box("tasks"), await box("today")];
await done();
out.tallRows = await ev(`${tile("tasks")}.querySelectorAll(".tf-row[data-uid]").length`);
await ev(`${tile("tasks")}.scrollIntoView({ block: "start" })`); await shot("talls");
await ev(`import("/homeorder.js").then(m => { m.setOrder(m.order(), { ...m.sizes(), today: "2x1" }); return import("/api.js"); }).then(m => m.store.listeners.forEach(f => f(m.store.state)))`);
await sleep(300);
const p = await mid("today"); await touch("touchStart", p.x, p.y); await touch("touchEnd"); await sleep(400);
out.day = await ev(`document.querySelectorAll('.detail.today [data-card="events"] .td-row').length`);
await shot("day");
// The tile's events change under the open view; its row still opens its own, by a key too
out.own = await ev(`(async () => {
  const real = fetch, r = await (await real("/api/calendar/today")).json(), row = [...document.querySelectorAll('.detail.today [data-card="events"] .td-row')].at(-1), title = row.querySelector(".td-title").textContent;
  window.fetch = async (u, o) => String(u).includes("/api/calendar/today") ? new Response(JSON.stringify({ ...r, events: r.events.slice(1) }), { status: 200 }) : real(u, o);
  document.dispatchEvent(new Event("visibilitychange")); await new Promise(f => setTimeout(f, 400));
  window.fetch = real;
  [...document.querySelectorAll('.detail.today .td-row')].find(r => r.textContent.includes(title)).dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); await new Promise(f => setTimeout(f, 200));
  return [...document.querySelectorAll(".td-s-title")].at(-1).textContent === title; })()`);
// A small Tasks opens the list it shows, whatever the large one's switch was left at
out.view = await ev(`(async () => { let seen = "";
  addEventListener("nightdrive:tasks-view", e => { seen = e.detail.view; e.stopImmediatePropagation(); }, { capture: true, once: true });
  const t = ${tile("tasks")}; t.querySelector('.nt-segs [data-view="today"]')?.click(); t.querySelector(".tf-cap, .tf-head, .tile-face").click(); return seen; })()`);
await ev(`document.querySelectorAll(".td-sheet .close").forEach(b => b.click())`);
await ev(`history.back()`); await sleep(500);
if (!wide && MOTION === "move") {
  await cmd("Network.enable"); await cmd("Network.setBlockedURLs", { urls: ["*/api/deck/cover*"] });
  await reload();
  out.nocover = await ev(`!!${tile("deck")}.querySelector(".tile-ic svg")`);
  await cmd("Network.setBlockedURLs", { urls: [] });
  out.cover = await until(`${tile("deck")}.querySelector(".dk-cover")?.naturalWidth > 0`, 15000);
}
""" + END


@unittest.skipUnless(edit.CHROMIUM and edit.NODE, "needs Chromium and Node for a headless page")
class HomeSizeTest(unittest.TestCase):
    def check(self, width, height, motion="move"):
        s, orders = edit.HomeEditTest.drive(width, height, motion, LOW)
        self.assertFalse(s["sized0"])
        self.assertEqual(s["hidden"], "none")
        self.assertFalse(s["tap"])
        self.assertTrue(s["still"])
        self.assertEqual(s["wobble"], [False, None])
        self.assertNotIn("sizes", s["alone"])
        self.assertEqual((s["dragged"]["at"], s["dragged"]["over"]), ("3", 0), s["dragged"])
        self.assertEqual((s["dropped"]["at"], s["dropped"]["over"]), ("3", 0), s["dropped"])
        self.assertEqual(s["low"], [88, 88] if width > 600 else [66, 66])     # a size given makes no other tile higher
        self.assertEqual(len(s["rows"]), 3)
        self.assertTrue(s["clean"] and s["ended"])
        self.assertEqual(s["reloaded"], s["dropped"])
        self.assertEqual(s["reloaded"]["order"][:2], ["tasks", "today"])
        self.assertEqual(list(s["home"]["sizes"].values()), [{"reader": "4x2"}])
        self.assertEqual((s["stops"]["at"], s["stopped"]["at"]), ("1", "1"))
        self.assertGreater(s["stops"]["w"], s["stopped"]["w"])      # it gives
        self.assertEqual((s["down"]["at"], s["music"]["at"]), ("4", "4"), s)
        self.assertGreater(s["excerpts"], 2)
        self.assertEqual(s["next"], 2)
        self.assertEqual(s["over"], 0)
        self.assertEqual(s["spills"], [])
        self.assertTrue(s["old"])
        self.assertEqual(list(orders.values()), [["tasks", "today", "notes", "deck"]])
        return s

    def tall(self, width, height, motion="move"):
        s, _ = edit.HomeEditTest.drive(width, height, motion, TALL)
        was, held, kept = s["right"]
        self.assertEqual((was["at"], held["at"], kept["at"], held["over"]), ("1", "2", "2", 0), s["right"])
        self.assertAlmostEqual(kept["x"] + kept["w"], was["x"] + was["w"], delta=1)      # its right edge stays
        self.assertLess(kept["x"], was["x"])
        self.assertTrue(s["corners"])
        if "icon" in s:
            self.assertEqual([t["at"] for t in s["icon"]], ["0", "2"], s["icon"])
        self.assertEqual([t.get("at") for t in s["tall0"]], [None, None])
        self.assertEqual((s["tall"]["at"], s["tall"]["over"], s["talls"][0]["at"]), ("3", 0, "3"), s["tall"])
        self.assertIn(s["talls"][1]["at"], ("3", "4", "5"))
        self.assertEqual(s["tallRows"], 3)
        self.assertEqual(s.get("upper", "today tasks tasks today"), "today tasks tasks today")
        self.assertGreater(s["day"], 1)
        self.assertTrue(s["own"])
        self.assertEqual(s["view"], "needs")
        self.assertTrue(s.get("nocover", True) and s.get("cover", True))

    def test_phone(self):
        s = self.check(390, 844)
        self.assertGreater(s["reloaded"]["w"], 340)         # its whole width

    def test_ipad(self):
        s = self.check(1180, 820)
        self.assertLess(s["reloaded"]["w"], 400)            # half the home

    def test_large_phone_reduced_motion(self):
        self.check(440, 956, "reduce")

    def test_tall_phone(self):
        self.tall(390, 844)

    def test_tall_ipad(self):
        self.tall(1180, 820)

    def test_tall_large_phone_reduced_motion(self):
        self.tall(440, 956, "reduce")


if __name__ == "__main__":
    unittest.main()
