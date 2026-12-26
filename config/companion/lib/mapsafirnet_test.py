"""How the page asks Fintraffic for the charging points (web/mapsafirnet.js, #6021) in Node, with a made-up service, store and clock: the
country once a day, the states each minute and only what has changed, an old "free" not shown, and what a failure leaves.

    .github/ci/check.py --test config/companion/lib/mapsafirnet_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
NODE = shutil.which("node")
PARTS = {
    "mapsnet.js": "export const request = (url, o) => globalThis.service(url, o);",
    "mapscache.js": "const s = globalThis.kept; export const kept = async (_, k) => s.get(k) || null; export const keep = async (_, k, data, more) => { s.set(k, { data, ...more }); };",
    "mapsafirworker.js": """import { distil, take } from "./mapsafir.js";
const json = b => JSON.parse(new TextDecoder().decode(b));
export const distilled = async d => { try { if (!d.states) return distil(json(d.locations), json(d.tariffs)); const p = json(d.states); return { at: p.modifiedAt, states: take({}, p.statuses) }; } catch { return null; } };""",
}
JS = r"""
import { pathToFileURL } from "node:url";
const dir = pathToFileURL(process.argv[1]), out = {};
let clock = Date.parse("2026-12-26T10:00:00Z"), asked = [], status = 200, changes = [], pages = 1, junk = false, noPlaces = false;
Date.now = () => clock;
globalThis.kept = new Map();
const at = () => new Date(clock).toISOString(), P = "FI*AAA*1";
let now = { [P]: "AVAILABLE", "FI*AAA*2": "CHARGING" };
const rows = d => Object.entries(d).map(([evseId, s]) => ({ evseId, status: s, lastUpdatedAt: at() }));
globalThis.service = async (url, o) => {
  const u = new URL(url), path = u.pathname.split("/v1/")[1];
  asked.push(path + (o.headers ? " named" : "") + (u.searchParams.get("cursor") ? " cursor" : ""));
  if (status !== 200) return { status };
  if (noPlaces && path === "locations/all") return { status: 500 };
  const evses = [P, "FI*AAA*2"].map(id => ({ id, connectors: [{ standard: "IEC_62196_T2_COMBO", powerType: "DC", maxElectricPower: 150000, tariffIds: [] }] }));
  const body = path === "locations/all" ? { features: [{ geometry: { coordinates: [25, 60] }, properties: { name: "Yard", evses } }] } : path === "tariffs/all" ? { tariffs: [] }
    : path === "locations/statuses/all" ? { modifiedAt: at(), statuses: rows(now) }
    : { modifiedAt: at(), statuses: rows(Object.assign({}, ...changes)), pagination: --pages > 0 ? { nextCursor: "x" } : {} };
  return { status, body: new TextEncoder().encode(junk ? "<html>" : JSON.stringify(body)) };
};
let n = 0;
const page = () => import(`${dir}/${++n}/mapsafirnet.js`);
const look = async (m, force) => { asked = []; try { const d = await m.charging(force); return [asked.sort(), d.states[P]?.[0] || "", d.sites.length, d.trouble]; } catch (e) { return [asked.sort(), e.message]; } };
const later = s => { clock += s * 1000; };

const none = await page();
status = 0; out.none = await look(none);
out.soon = await look(none);
out.forced = await look(none, true);
noPlaces = true; status = 200; out.half = await look(none, true);
out.rest = await look(none, true);
noPlaces = false; kept.clear(); asked = [];
status = 429; out.busy = await look(await page());
status = 200; junk = true; out.junk = await look(await page());
junk = false; asked = [];
let m = await page();
const both = await Promise.all([m.charging(), m.charging()]);
out.once = both[0] === both[1];
out.minute = await look(m);
later(60); changes = [{ [P]: "CHARGING" }]; out.changed = await look(m);
later(60); pages = 2; changes = [{ [P]: "AVAILABLE" }]; out.paged = await look(m);
later(60); pages = 9; now = { [P]: "CHARGING" }; out.many = await look(m);
later(60); pages = 1; const next = await page();
asked = []; const had = await next.keptPoints(); out.had = [asked, had.sites.length, had.states[P]?.[0] || ""];
out.anew = await look(next);          // opened again: from the store, and only the changes
later(60); status = 503; out.failed = await look(m);
later(700); out.old = await look(m);
status = 200; later(3600); out.whole = await look(m);
later(24 * 3600); status = 503; out.day = await look(m);
later(60); out.again = await look(m);
status = 200; later(700); out.renewed = await look(m);
later(25 * 3600); changes = []; now = {}; out.silent = (await look(m))[1];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs Node to run the page's scripts")
class Asks(unittest.TestCase):
    maxDiff = None

    def test_how_it_is_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in range(1, 8):         # a page each: a module is loaded once for its address
                to = Path(tmp, str(n))
                to.mkdir()
                for name in ("mapsafirnet.js", "mapsafir.js"):
                    shutil.copy(WEB / name, to)
                for name, text in PARTS.items():
                    (to / name).write_text(text)
            done = subprocess.run([NODE, "--input-type=module", "-e", JS, tmp], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        s = json.loads(done.stdout)
        places, whole, changed = ["locations/all", "tariffs/all"], "locations/statuses/all", "locations/statuses named"
        first, small = [places[0], whole, places[1]], [whole, places[1]]
        no = "Can't connect to the charging data service."
        self.assertEqual(s["none"], [small, no], "the big one isn't fetched when the small one fails")
        self.assertEqual(s["soon"], [[whole], no], "not the places again each minute")
        self.assertEqual(s["forced"], [small, no])
        self.assertEqual((s["half"][0], s["rest"][0]), (first, [places[0]]), "the prices that came are kept for the next try")
        self.assertEqual(s["had"], [[], 1, "f"], "what is on the device (written down every five minutes), with nothing asked")
        self.assertEqual(s["none"], [small, "Can't connect to the charging data service."])
        self.assertEqual(s["busy"], [small, "The charging data service is busy. Try again in a moment."])
        self.assertEqual(s["junk"], [first, "The charging data service sent an unexpected answer."])
        self.assertTrue(s["once"], "two that ask at once are answered by one")
        self.assertEqual(s["minute"], [[], "f", 1, ""])
        self.assertEqual(s["changed"], [[changed], "t", 1, ""])
        self.assertEqual(s["paged"], [[changed, changed + " cursor"], "f", 1, ""])
        self.assertEqual(s["many"], [[changed, *[changed + " cursor"] * 3, whole], "t", 1, ""], "too many changes: the whole")
        self.assertEqual(s["anew"][0], [changed])
        self.assertEqual(s["failed"], [[changed], "t", 1, "The charging data service returned an error (503)."])
        self.assertEqual(s["old"][1:], ["", 1, "The charging data service returned an error (503)."], "older than ten minutes isn't known")
        self.assertEqual(s["whole"][0], [whole], "an hour old: whole again")
        self.assertEqual((s["day"][0][-1], s["day"][2]), (places[1], 1), "yesterday's places do")
        self.assertNotIn(places[1], s["again"][0], "not tried each minute")
        self.assertIn(places[0], s["renewed"][0])
        self.assertEqual(s["silent"], "", "none told in a day")


if __name__ == "__main__":
    unittest.main()
