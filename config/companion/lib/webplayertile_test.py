"""The home's players, Now playing and Podcasts, at every size (#5997): the cover is square with the same room above, below
and on its left; from 4×2 the title, the buttons and the playhead are one column on its right, level with its upper and
lower edge, wide enough for the times and a bar between them; nothing runs over another or out of the tile. A phone, a
narrow one and an iPad, a long and a short title. The demo's server in a headless Chromium (webhomeedit_test.py's), the
app's podcast player made up. SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webplayertile_test.py
"""
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webhomeedit_test as edit  # noqa: E402

PLAYER = r"""window.nightdrive = { version: 8, podcasts: (() => {
  let s = { id: "", playing: false, loading: false, at: 0, length: 0 };
  const emit = () => setTimeout(() => dispatchEvent(new CustomEvent("nightdrive-podcasts", { detail: { ...s } })), 0);
  return { look: emit, play(id) { s = { id, playing: true, loading: false, at: 4040, length: 7820 }; emit(); }, pause() {}, skip() {} };
})() };"""

DRIVE = edit.DRIVE[:edit.DRIVE.index("// A finger that moves at once")] + r"""
await cmd("Page.enable");
await cmd("Page.addScriptToEvaluateOnNewDocument", { source: """ + "`" + PLAYER + "`" + r""" });
await cmd("Page.reload"); await sleep(300); await until(ready);
await until(`import("/podcastsdata.js").then(p => p.data.loaded && !!p.data.new[0])`);
await ev(`import("/podcastsdata.js").then(p => p.bridge.play(p.data.new[0].id))`);
await until(`import("/podcastsdata.js").then(p => p.data.now?.id === p.live.id || p.live.playing)`); await sleep(600);
out.tiles = [];
for (const size of ["none", "1x1", "2x1", "4x1", "4x2", "4x3"]) for (const len of ["short", "long"]) {
  await ev(`(async () => {
    const o = await import("/homeorder.js"), a = await import("/api.js"), p = await import("/podcastsdata.js");
    const long = ${len === "long"}, title = long ? "The Long Way Round the Harbour in the Rain (Live, 2019 Remaster)" : "Low Tide";
    // The computer's next state would bring its own track back
    window.real ??= (() => { let s = a.store.state; Object.defineProperty(a.store, "state", { get: () => ({ ...s, deck: window.track }), set: v => { s = v; } }); return s; })();
    window.track = { ...window.real.deck, ...({ title, artist: long ? "The Lighthouse Keepers' Orchestra" : "Mira", album: long ? "Every Evening by the Water" : "Bay", liked: false,
      duration_ms: 754000, position_ms: 312000, playing: true, at: Date.now() }) };
    for (const e of [...p.data.new, ...p.data.queue, p.data.now]) if (e?.id === p.live.id) e.title = title;
    o.setOrder(["deck", "podcasts", "tasks", "today"], ${size === "none" ? "{}" : `{ deck: "${size}", podcasts: "${size}", tasks: "2x1", today: "2x1" }`});
    a.store.listeners.forEach(f => f(a.store.state));
  })()`);
  await sleep(500);
  await until(`[...document.querySelectorAll('[data-tile="deck"] img, [data-tile="podcasts"] img')].every(i => i.complete)`, 3000);
  await ev(`document.querySelector('[data-tile="deck"]').scrollIntoView({ block: "start" })`); await sleep(100);
  out.tiles.push(...await ev(`["deck", "podcasts"].flatMap(id => {
    const t = document.querySelector('[data-tile="' + id + '"]'), b = t.getBoundingClientRect(), line = parseFloat(getComputedStyle(t).borderTopWidth);
    const at = sel => { const e = [...t.querySelectorAll(sel)].find(e => e.getClientRects().length); if (!e) return null; const r = e.getBoundingClientRect();
      return { l: r.left - b.left - line, t: r.top - b.top - line, r: b.right - line - r.right, b: b.bottom - line - r.bottom, w: r.width, h: r.height }; };
    const deck = id === "deck";
    return [{ id, size: "${size}", len: "${len}", w: b.width, h: b.height, cover: at(deck ? ".tile-ic" : ".tf-big, .tf-mid, .tile-ic"),
      title: at(deck ? ".tile-name" : ".tf-side b, .tf-words b, .tile-name"), by: at(deck ? ".tile-state" : ".tf-side > span, .tf-words span, .tile-state"),
      buttons: at(deck ? ".dk-btns" : ".tf-btns, .tf-main"), bar: at(deck ? ".dk-bar" : ".tf-head"), track: at(deck ? ".dk-track" : ".tf-track"), more: at(".tf-sec") }]; })`));
  if (SHOTS) {
    const r = await ev(`(() => { const [a, b] = ["deck", "podcasts"].map(i => document.querySelector('[data-tile="' + i + '"]').getBoundingClientRect());
      const x = Math.min(a.left, b.left) - 6, y = Math.min(a.top, b.top) - 6; return { x, y, width: Math.max(a.right, b.right) + 6 - x, height: Math.max(a.bottom, b.bottom) + 6 - y }; })()`);
    (await import("node:fs")).writeFileSync(SHOTS + "/" + W + "-" + size + "-" + len + ".png",
      Buffer.from((await cmd("Page.captureScreenshot", { format: "png", clip: { ...r, scale: 2 } })).result.data, "base64"));
  }
}
// The computer off: the last track's title and ▶, neither over the other
await ev(`(async () => { const o = await import("/homeorder.js"), a = await import("/api.js");
  o.setOrder(["deck", "tasks", "today"], { deck: "4x2" }); window.track = null; document.body.classList.add("machine-off"); a.store.listeners.forEach(f => f(a.store.state)); })()`);
await sleep(300);
out.off = await ev(`(() => { const t = document.querySelector('[data-tile="deck"]'), n = t.querySelector(".tile-name").getBoundingClientRect(), b = t.querySelector(".dk-btns").getBoundingClientRect();
  return { title: t.querySelector(".tile-name").textContent, buttons: t.querySelectorAll(".dk-btn").length, under: b.top - n.bottom }; })()`);
await shot("off");
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(edit.CHROMIUM and edit.NODE, "needs Chromium and Node for a headless page")
class PlayerTileTest(unittest.TestCase):
    # Each width with a browser and a server of its own, all at once (webhomeedit_test.py's way)
    SIZES = {"phone": (390, 844), "narrow": (320, 640), "ipad": (1180, 820), "upright": (820, 1180)}

    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(len(cls.SIZES)) as pool:
            cls.runs = {name: pool.submit(edit.HomeEditTest.drive, *size, "reduce", DRIVE) for name, size in cls.SIZES.items()}

    def check(self, name):
        width = self.SIZES[name][0]
        s, _ = self.runs[name].result()
        self.assertEqual(len(s["tiles"]), 24)
        for t in s["tiles"]:
            size, cover = t["size"], t["cover"]
            with self.subTest(tile=t["id"], size=size, title=t["len"]):
                if os.environ.get("MEASURE"):
                    print({k: {a: round(b) for a, b in v.items()} if isinstance(v, dict) else v for k, v in t.items()})
                self.assertAlmostEqual(cover["w"], cover["h"], delta=.5)
                if t["id"] == "podcasts" and size in ("none", "1x1", "2x1"):
                    continue                        # its app's icon there, as the other low tiles'
                if size == "1x1":                   # a cell isn't square: the cover fills its shorter side
                    self.assertAlmostEqual(min(cover["t"], cover["l"]), 10, delta=1)
                else:
                    self.assertAlmostEqual(cover["t"], cover["l"], delta=1)
                if size != "4x3":
                    self.assertAlmostEqual(cover["b"], cover["t"], delta=1)
                for part in ("title", "by", "buttons", "bar"):
                    if p := t[part]:
                        self.assertGreaterEqual(p["l"], cover["l"] + cover["w"] + 5, part)
                        self.assertTrue(p["r"] >= 0 and p["b"] >= 0 and p["t"] >= 0, (part, p))
                if size not in ("4x2", "4x3"):
                    if t["bar"] and t["buttons"]:
                        self.assertLessEqual(t["bar"]["l"] + t["bar"]["w"], t["buttons"]["l"])
                    continue
                self.assertAlmostEqual(t["title"]["t"], cover["t"], delta=3)
                self.assertAlmostEqual(t["bar"]["b"], cover["b"], delta=3)
                self.assertGreaterEqual(t["track"]["w"], 24 if width < 390 else 40)
                rows = [t[k] for k in ("title", "by", "buttons", "bar")]
                for a, b in zip(rows, rows[1:]):
                    self.assertGreaterEqual(b["t"], a["t"] + a["h"] - 1, rows)
                if t["more"]:
                    self.assertGreater(t["more"]["t"], cover["t"] + cover["h"])

        self.assertEqual((s["off"]["title"][:8], s["off"]["buttons"]), ("The Long", 1))
        self.assertGreaterEqual(s["off"]["under"], 0)

    def test_phone(self):
        self.check("phone")

    def test_narrow(self):
        self.check("narrow")

    def test_ipad(self):
        self.check("ipad")

    def test_upright(self):
        self.check("upright")


if __name__ == "__main__":
    unittest.main()
