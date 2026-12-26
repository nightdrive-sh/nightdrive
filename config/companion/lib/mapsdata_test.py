"""The Maps view's queue of changes (web/mapsdata.js, #6020) in Node, with a made-up computer and store: an Undo while its change is on
its way or its answer lost, a change made after that, two windows of the page, and the computer off.

    .github/ci/check.py --test config/companion/lib/mapsdata_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
NODE = shutil.which("node")
API = """
const w = globalThis.opening;
export const store = w.store, toast = m => w.toasts.push(m), timeout = () => undefined, subscribe = fn => { w.state = fn; };
"""
JS = r"""
import { pathToFileURL } from "node:url";
const dir = process.argv[1], out = {};
const kept = new Map(), windows = [], sent = [];
globalThis.localStorage = { getItem: k => kept.get(k) ?? null, setItem(k, v) { kept.set(k, v); const by = now; for (const w of windows) if (w !== by) queueMicrotask(() => as(w, () => w.storage?.({ key: k }))); } };
let now = null;
const as = (w, fn) => { const was = now; now = w; try { return fn(); } finally { now = was; } };
globalThis.addEventListener = (n, fn) => { if (n === "storage") globalThis.opening.storage = fn; };
// The computer: mode on, off (the app's 503), hang (done, but the answer waits), lost (done, no answer)
let mode = "on", places = [], held = [];
const did = new Map();
const key = p => p.key || p.id;
function does(what, { op, was, whole, ...b }) {
  if (did.has(op)) return did.get(op);
  let a = {};
  if (what === "save") { const p = { note: "", ...(places.find(x => x.key === key(b)) || whole), ...b, saved: true }; p.key = key(b); places = [...places.filter(x => x.key !== p.key), p]; a = { saved: p }; }
  if (what === "remove") { a = { removed: places.find(p => p.key === b.key) || null }; places = places.filter(p => p.key !== b.key); }
  did.set(op, a);
  return a;
}
globalThis.fetch = async (path, o) => {
  const reply = (status, body) => ({ ok: status === 200, status, json: async () => JSON.parse(JSON.stringify(body)) });
  if (mode === "off") return reply(503, { error: "off" });
  if (!o?.method) return reply(200, { places });
  const what = path.split("/").at(-1), body = JSON.parse(o.body);
  sent.push(what);
  const a = does(what, body), list = places;
  if (mode === "lost") throw new TypeError("gone");
  if (mode === "hang") await new Promise(r => held.push(r));
  return reply(200, { places: list, ...a });
};
let n = 0;
async function page() {
  const w = globalThis.opening = { store: { online: true }, toasts: [] };
  windows.push(w);
  w.m = await import(`${pathToFileURL(dir)}/${++n}/mapsdata.js`);
  return w;
}
const rest = () => new Promise(r => setTimeout(r, 20));
const names = list => list.map(p => `${p.name}:${p.note || ""}`);
const fresh = async () => { windows.length = 0; kept.clear(); did.clear(); places = []; mode = "on"; held = []; return page(); };
const P = { id: "N1", name: "Cafe", lat: 1, lng: 2, address: ["Street 1"], full: ["Street 1"], glyph: "coffee" };
const say = (name, note = "") => ({ name, note });
// save() makes a place's key of its id; the made-up computer's is the page's own
const mine = w => w.m.data.places[0];

let a = await fresh();
mode = "hang";
let undo = a.m.save(P, say("Cafe")); await rest();
undo(); out.undoneShown = names(a.m.data.places);
a.m.save(P, say("Cafe", "second")); out.againShown = names(a.m.data.places);
mode = "on"; held.forEach(r => r()); await rest();
out.again = [names(places), names(a.m.data.places)];

a = await fresh();
a.m.save(P, say("Cafe", "old")); await rest();
mode = "lost"; undo = a.m.remove(mine(a)); await rest();
out.lost = names(places);
undo(); did.clear();                            // the computer was restarted: it knows no change it did
mode = "on"; await a.m.load(); await rest();
out.restarted = [names(places), names(a.m.data.places), JSON.parse(kept.get("nightdrive.maps")).queue.length];

a = await fresh(); let b = await page();
mode = "off";
undo = as(b, () => b.m.save(P, say("Cafe"))); await rest();
out.both = [names(a.m.data.places), names(b.m.data.places)];
as(b, undo); await rest();
out.neither = [names(a.m.data.places), names(b.m.data.places), a.m.data.waiting, b.m.data.waiting];
mode = "on"; await as(a, () => a.m.load()); await rest();
out.stays = names(places);

mode = "off";
undo = as(b, () => b.m.save(P, say("Cafe"))); await rest();
mode = "on"; await as(a, () => a.m.load()); await rest();          // the other window sends it
out.sentByA = [names(places), b.m.data.waiting];
as(b, undo); await rest();
out.undoneByB = names(places);

// The user's own order (plugins/maps/lib/favorder.py), Home first all the same, and one saved here last until the computer says
a = await fresh();
const F = (name, more) => ({ id: name, key: name, name, lat: 1, lng: 2, saved: true, which: "", ...more });
places = [F("Home", { which: "home" }), F("c", { order: 0 }), F("a", { order: 1 }), F("b", { order: 2 })];
await a.m.load(); await rest();
mode = "off"; a.m.save({ ...P, id: "N2" }, say("aa")); await rest();
out.ordered = a.m.data.places.map(p => p.name);
mode = "on"; a = await fresh();
places = [F("c"), F("a"), F("Home", { which: "home" })];
await a.m.load(); await rest();
out.byName = a.m.data.places.map(p => p.name);
out.bare = "order" in a.m.bare(F("c", { order: 0 }));
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(NODE, "needs Node to run the page's scripts")
class Queue(unittest.TestCase):
    def test_the_queue(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "package.json").write_text('{"type": "module"}')
            for n in range(1, 9):           # a copy for each window: a module is loaded once for each address
                (Path(d) / str(n)).mkdir()
                for name in ("mapsdata.js", "mapskey.js"):
                    shutil.copy(WEB / name, Path(d) / str(n))
                (Path(d) / str(n) / "api.js").write_text(API)
            done = subprocess.run([NODE, "--input-type=module", "-e", JS, d], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        s = json.loads(done.stdout)
        with self.subTest("an Undo of one on its way, then saved again"):
            self.assertEqual(([], ["Cafe:second"]), (s["undoneShown"], s["againShown"]))
            self.assertEqual([["Cafe:second"], ["Cafe:second"]], s["again"])
        with self.subTest("a removal whose answer was lost, undone, and the computer restarted"):
            self.assertEqual([], s["lost"])
            self.assertEqual([["Cafe:old"], ["Cafe:old"], 0], s["restarted"])
        with self.subTest("two windows with the computer off"):
            self.assertEqual([["Cafe:"], ["Cafe:"]], s["both"])
            self.assertEqual([[], [], 0, 0], s["neither"])
            self.assertEqual([], s["stays"], "undone in one, sent by the other")
        with self.subTest("sent by one window, undone in the other"):
            self.assertEqual([["Cafe:"], 0], s["sentByA"])
            self.assertEqual([], s["undoneByB"])
        with self.subTest("the order"):
            self.assertEqual((["Home", "c", "a", "b", "aa"], ["Home", "a", "c"], False), (s["ordered"], s["byName"], s["bare"]))


if __name__ == "__main__":
    unittest.main()
