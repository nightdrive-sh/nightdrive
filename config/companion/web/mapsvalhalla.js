// A route found by the device itself (#6114), when the computer doesn't answer: FOSSGIS's public Valhalla, which a page may ask (its CORS
// is open) and whose rules the desktop keeps too (plugins/maps/lib/valhalla.py): a request a second at most, one at a time, answers kept for a
// day, the app named. A page can't name itself in the User-Agent, so it says so in X-Client-Id, as Valhalla's README asks of apps.
// Only the ways: what the car has left, the traffic and keeping to a way picked are the computer's to work out.
// maps_route_same_test.py holds waysOf to valhalla.py's own on the same answer: change them together.
import { request } from "./mapsnet.js";
import { keep, kept } from "./mapscache.js";

const BASE = "https://valhalla1.openstreetmap.de/route", CLIENT = "nightdrive.sh";
const DAY_MS = 24 * 3600 * 1000, GAP_MS = 1100, WAIT_MS = 25000;
const OTHERS = 2;
const MODES = { car: "auto", bike: "bicycle", foot: "pedestrian" };
const WORDS = { car: "by car", bike: "by bike", foot: "on foot" };

// An encoded polyline of six decimals, as [[lng, lat] …]
export function decode(text) {
  const out = [], at = [0, 0];
  let i = 0;
  while (i < text.length) {
    for (const axis of [0, 1]) {
      let shift = 0, value = 0, bits;
      do {
        bits = text.charCodeAt(i++) - 63;
        value |= (bits & 31) << shift;
        shift += 5;
      } while (bits >= 32);
      at[axis] += value & 1 ? ~(value >> 1) : value >> 1;
    }
    out.push([+(at[1] / 1e6).toFixed(6), +(at[0] / 1e6).toFixed(6)]);
  }
  return out;
}

function way(trip) {
  const line = [], parts = [], streets = new Map();
  let steps = 0;
  for (const leg of trip.legs) {
    parts.push({ metres: Math.round(leg.summary.length * 1000), seconds: Math.round(leg.summary.time), step: steps, point: line.length });
    for (const p of decode(leg.shape)) line.push(p);
    steps += leg.maneuvers.length;
    for (const m of leg.maneuvers) if (m.street_names?.length) streets.set(m.street_names[0], (streets.get(m.street_names[0]) || 0) + Math.round(m.length * 1000));
  }
  const s = trip.summary, box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of line) { box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], y); box[2] = Math.max(box[2], x); box[3] = Math.max(box[3], y); }
  return { metres: Math.round(s.length * 1000), seconds: Math.round(s.time), toll: !!s.has_toll, ferry: !!s.has_ferry,
           via: [...streets].sort((a, b) => b[1] - a[1]).map(([name]) => name), line, parts, box };
}
// Valhalla's answer as the ways, the best first, each by the street it goes the longest on that none before it was named by
export function waysOf(answer) {
  const ways = [answer, ...(answer.alternates || [])].map(t => way(t.trip)), named = new Set();
  for (const w of ways) { w.via = w.via.find(s => !named.has(s)) || ""; named.add(w.via); }
  return ways;
}
export function refused(answer, mode) {
  const code = answer?.error_code, most = /(\d+) meters/.exec(answer?.error || "");
  if (code === 154) return `Too far ${WORDS[mode]}${most ? `: the limit is ${Math.floor(most[1] / 1000)} km in a straight line.` : "."}`;
  if (code === 150) return "Too many stops: at most 8.";
  if (code === 171) return "There is no road or path near one of the places.";
  if ([170, 441, 442].includes(code)) return `No route found ${WORDS[mode]}.`;
  return "";
}

let line = Promise.resolve(), asked = 0;
const turn = () => line = line.then(async () => {
  const wait = asked + GAP_MS - Date.now();
  if (wait > 0) await new Promise(r => setTimeout(r, wait));
  asked = Date.now();
});
const read = body => { try { return JSON.parse(new TextDecoder().decode(body)); } catch { return null; } };

// places: { lat, lng } each; now: one is where the device is, and nothing of it is kept. Throws what is to be said; e.away: it couldn't be reached
export async function find({ places, mode, now }, signal) {
  const spots = places.map(p => ({ lat: +p.lat.toFixed(5), lon: +p.lng.toFixed(5) }));
  const url = `${BASE}?${new URLSearchParams({ json: JSON.stringify({ locations: spots, costing: MODES[mode], ...(spots.length === 2 && { alternates: OTHERS }), language: "en-US", units: "kilometers" }) })}`;
  const old = now ? null : await kept("answers", url);
  if (old && Date.now() - old.at < DAY_MS) return old.data;
  await turn();
  if (signal.aborted) throw new DOMException("", "AbortError");
  const r = await request(url, { signal, headers: { "X-Client-Id": CLIENT }, ms: WAIT_MS });
  if (signal.aborted) throw new DOMException("", "AbortError");
  const answer = r.status ? read(r.body) : null;
  if (r.status === 200) {
    let ways;
    try { ways = waysOf(answer); } catch { throw new Error("The route service sent an unexpected answer."); }
    if (!now) keep("answers", url, ways);
    return ways;
  }
  if (old && !r.status) return old.data;
  if (!r.status) throw Object.assign(new Error("Can't connect to the route service."), { away: true });
  throw new Error(refused(answer, mode) || (r.status === 429 ? "The route service is busy. Try again in a moment." : `The route service returned an error (${r.status}).`));
}
