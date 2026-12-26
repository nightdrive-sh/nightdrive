// Fintraffic's charging points asked by the device itself (#6021), so they show with the computer off: the whole country at
// once, so nobody learns where the user looks. As lib/fintraffic.py keeps them: the places and prices for a day, the
// states a minute, of which only what has changed is asked for. Kept on the device (mapscache.js), and nothing is asked before
// the user turns them on or opens a charging point.
// The service's name for its clients goes with the changes. Not with the whole ones: those come from files that refuse the
// browser's question whether the header may be sent.
import { distilled } from "./mapsafirworker.js";
import { heard, take } from "./mapsafir.js";
import { request } from "./mapsnet.js";
import { keep, kept } from "./mapscache.js";

const BASE = "https://afir.digitraffic.fi/api/charging-network/v1/";
const NAME = { "Digitraffic-User": "Nightdrive/Maps" };
const DAY = 24 * 3600 * 1000, MINUTE = 55 * 1000, WHOLE = 3600 * 1000, AGAIN = 600 * 1000;
const WRITE = 5 * 60 * 1000;          // the states are written down this often: a second start then asks for the changes alone
const LONG_MS = 60000;                // the country's places are 1.5 MB on the way
const FORMAT = 1;                     // of the kept copy: one of another is read again
let places = null, failed = 0;        // { read, sites, tariffs }; when a renewal last failed
let states = null, written = 0;       // { at (the service's), read, whole, states }

const wrong = "The charging data service sent an unexpected answer.";
async function ask(path, more) {
  const r = await request(BASE + path, { ms: LONG_MS, ...more });
  if (r.status === 200) return r.body;
  throw new Error(r.status === 429 ? "The charging data service is busy. Try again in a moment."
    : r.status ? `The charging data service returned an error (${r.status}).` : "Can't connect to the charging data service.");
}
const fresh = (when, age) => { const old = Date.now() - when; return old >= 0 && old < age; };

async function readPlaces() {
  places ??= await kept("charging", "places").then(r => r?.format === FORMAT ? r.data : null);
  if (places && (fresh(places.read, DAY) || fresh(failed, AGAIN))) return;
  try {
    const [locations, tariffs] = await Promise.all([ask("locations/all"), ask("tariffs/all")]);
    const got = await distilled({ locations, tariffs });
    if (!got) throw new Error(wrong);
    places = { read: Date.now(), ...got };
    failed = 0;
    keep("charging", "places", places, { format: FORMAT });
  } catch (e) {
    if (!places) throw e;
    failed = Date.now();               // the ones there are do, rather than a try each minute
  }
}
// The states with what has changed since; null when that is more than a few pages, for the whole to be read
async function changes(d) {
  const all = { ...d.states };
  let cursor = "";
  for (let i = 0; i < 4; i++) {
    const page = JSON.parse(new TextDecoder().decode(await ask("locations/statuses?" + new URLSearchParams({ modifiedAfter: d.at, ...(cursor && { cursor }) }), { headers: NAME })));
    take(all, page.statuses);
    cursor = page.pagination.nextCursor;
    if (!cursor) return { ...d, at: page.modifiedAt, read: Date.now(), states: all };
  }
  return null;
}
async function readStates() {
  states ??= (await kept("charging", "states"))?.data || null;
  if (states && fresh(states.read, MINUTE)) return "";
  try {
    let next = states && fresh(states.whole, WHOLE) ? await changes(states) : null;
    if (!next) {
      const got = await distilled({ states: await ask("locations/statuses/all") });
      if (!got) throw new Error(wrong);
      next = { ...got, read: Date.now(), whole: Date.now() };
    }
    states = next;
    if (!fresh(written, WRITE)) { written = Date.now(); keep("charging", "states", states); }
    return "";
  } catch (e) {
    return e instanceof SyntaxError || e instanceof TypeError ? wrong : e.message;
  }
}

let going = null;
// → { sites, tariffs, pricesRead, states, read (s), trouble }; throws when there are no places at all. One at a time: the
// layer's and a card's are the same
export const charging = () => going ??= (async () => {
  const [, trouble] = await Promise.all([readPlaces(), readStates()]);
  // An old "free" is a drive for nothing: past ten minutes none is known
  const known = states && (!trouble || fresh(states.read, AGAIN)) ? heard(states.states, Date.now() / 1000) : {};
  return { sites: places.sites, tariffs: places.tariffs, pricesRead: places.read / 1000, states: known, read: (states?.read || 0) / 1000, trouble };
})().finally(() => { going = null; });
