// The Maps view's lookups (#6020): the search as one types (Photon), what a place is and what is at a point (Nominatim). Straight from
// the services, the computer on or off, within their policies: the search waits for a pause in the typing (maps.js) and
// drops the one before, Nominatim is asked only for a place the user opens and once a second at most, with the app's name,
// and every answer is kept (mapscache.js), an old one being better than none without a connection.
import { request } from "./mapsnet.js";
import { keep, kept } from "./mapscache.js";
import { coordinates, fromMany, fromNominatim, fromPhoton, setWords, spot } from "./mapsplace.js";

const PHOTON = "https://photon.komoot.io/api", NOMINATIM = "https://nominatim.openstreetmap.org/";
const AGENT = "NightdriveCompanion/0.1 (+https://nightdrive.sh)";      // the app, never who uses it
const DAY_MS = 24 * 3600 * 1000;
const GAP_MS = 1100;
const LIMIT = 8;
const NAMED = ["de", "en", "fr"];       // Photon has names in these; for any other it gives them as they are there
export const lang = (navigator.language || "en").split("-")[0];

let zones = {}, ready = null;
// The desktop's words for the tags, and the zones' cities, once
export const words = () => ready ??= (async () => {
  const [w, z] = await Promise.all(["osmwords", "zones"].map(async n => (await fetch(`/maps/${n}.json`)).json()));
  setWords(w);
  zones = z;
  return z;
})().catch(e => { ready = null; throw e; });

async function get(url, age, { signal, headers, service = "search service", turn } = {}) {
  const old = await kept("answers", url);
  if (old && Date.now() - old.at < age) return old.data;
  if (turn) await turn();
  if (signal?.aborted) throw new DOMException("", "AbortError");
  const r = await request(url, { signal, headers });
  if (signal?.aborted) throw new DOMException("", "AbortError");
  if (r.status === 200) {
    let data;
    try { data = JSON.parse(new TextDecoder().decode(r.body)); } catch { throw new Error(`The ${service} sent an unexpected answer.`); }
    keep("answers", url, data);
    return data;
  }
  if (old && !r.status) return old.data;
  throw new Error(r.status === 429 ? `The ${service} is busy. Try again in a moment.`
    : r.status ? `The ${service} returned an error (${r.status}).` : `Can't connect to the ${service}.`);
}

// view: where the map is; its middle to about a kilometre, which is enough for what is near, and tells no more
export async function search(text, view, signal) {
  await words();
  const point = coordinates(text);
  if (point) return [spot(point.lat, point.lng)];
  if (text.length < 2) return [];
  const q = new URLSearchParams({ q: text, limit: LIMIT + 4 });
  if (view) {
    q.set("lat", +view.lat.toFixed(2));
    q.set("lon", +view.lng.toFixed(2));
    q.set("zoom", Math.max(4, Math.min(16, Math.round(view.zoom))));
  }
  if (NAMED.includes(lang)) q.set("lang", lang);
  return fromPhoton(await get(`${PHOTON}?${q}`, DAY_MS, { signal }), LIMIT);
}

// One Nominatim request at a time, GAP_MS apart
let line = Promise.resolve(), asked = 0;
const turn = () => line = line.then(async () => {
  const wait = asked + GAP_MS - Date.now();
  if (wait > 0) await new Promise(r => setTimeout(r, wait));
  asked = Date.now();
});
function nominatim(path, more, signal) {
  const q = new URLSearchParams({ format: "jsonv2", addressdetails: 1, extratags: 1, ...more, "accept-language": lang });
  return get(`${NOMINATIM}${path}?${q}`, 7 * DAY_MS, { signal, headers: { "User-Agent": AGENT }, turn });
}
// The place of an id ("N1378007268"), or null when it is gone from the map
export async function lookup(id, signal) {
  await words();
  const [d] = await nominatim("lookup", { osm_ids: id }, signal);
  return d ? fromNominatim(d, zones) : null;
}
// What is at a point: a building or an address from close, a town or a country from afar. Out at sea, only the point
export async function here(lat, lng, zoom, signal) {
  await words();
  const level = zoom >= 15 ? 18 : Math.max(3, Math.round(zoom) + 1);
  const d = await nominatim("reverse", { lat: lat.toFixed(6), lon: lng.toFixed(6), zoom: level }, signal);
  return d.lat ? { ...fromNominatim(d, zones), lat, lng } : spot(lat, lng);
}
// What the tags of places tell (mapsplace.js fromMany), by their ids: asked in one request for those not kept, and with
// keptOnly for none (#6021). → { known: { id: … }, trouble }
const KNOWN = id => `known ${lang} ${id}`;
export async function many(ids, { keptOnly = false, signal } = {}) {
  await words();
  const rows = await Promise.all(ids.map(id => kept("answers", KNOWN(id)))), known = {}, ask = [];
  rows.forEach((r, i) => {
    if (r) known[ids[i]] = r.data;
    if (!r || Date.now() - r.at > 7 * DAY_MS) ask.push(ids[i]);
  });
  if (!ask.length || keptOnly) return { known, trouble: "" };
  try {
    const found = fromMany(await nominatim("lookup", { osm_ids: ask.sort().join(",") }, signal));
    for (const id of ask) keep("answers", KNOWN(id), known[id] = found[id] || { hours: "", cc: "", street: "", access: "" });
  } catch (e) {
    if (signal?.aborted) throw e;
    return { known, trouble: e.message };
  }
  return { known, trouble: "" };
}
export const zonesNow = () => zones;
