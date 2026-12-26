// Finland's charging points as Fintraffic gives them (#6021), made into sites: plugins/maps/lib/fintraffic.py and chargesources.py in the page's
// words, which say why each thing is so. maps_same_test.py runs both on the same data: change them together.
// The country's places are 41 MB of JSON, so they are read in a worker: mapsafirnet.js starts one from this file's own text, as a
// blob:, which is why it imports nothing.
export const COUNTRY = "Finland", ZONE = "Europe/Helsinki";
export const OUTLINE = [[19.0, 60.6], [19.1, 59.9], [20.2, 59.4], [22.8, 59.55], [25.0, 59.8], [26.6, 59.95], [27.4, 60.15], [28.0, 60.5], [28.9, 60.95],
  [29.5, 61.25], [30.3, 61.75], [31.7, 62.8], [31.4, 63.2], [30.3, 63.75], [30.7, 64.2], [30.2, 64.75], [29.85, 65.0], [30.15, 65.6],
  [30.3, 65.8], [29.2, 66.85], [30.15, 67.7], [29.6, 68.05], [28.8, 68.25], [28.7, 68.8], [29.1, 68.95], [29.45, 69.5], [28.2, 70.15],
  [27.6, 70.15], [26.3, 70.0], [25.6, 69.5], [25.6, 69.0], [24.8, 68.7], [23.7, 68.9], [22.2, 69.05], [21.4, 69.4], [20.4, 69.1],
  [20.85, 68.85], [21.9, 68.45], [22.6, 68.3], [23.4, 67.95], [23.4, 67.45], [23.7, 66.8], [23.55, 66.3], [24.05, 65.8], [24.0, 65.4],
  [22.0, 64.2], [20.6, 63.4], [20.0, 62.5]];
export const SITE = 60;                    // metres: stations this near one another are one site
const SILENT = 24 * 3600;                  // s: an operator's feed with nothing new in this long is dead
const GONE = ["FI*HLN"];                   // feeds of operators that have given the business up
const PLUGS = { IEC_62196_T2_COMBO: "ccs", IEC_62196_T2: "type2", CHADEMO: "chademo", MCS: "mcs", DOMESTIC_F: "socket" };
const STATES = { AVAILABLE: "f", CHARGING: "t", BLOCKED: "t", RESERVED: "t", OUTOFORDER: "x", INOPERATIVE: "x", REMOVED: "x" };
const TRIAL = /(^|[^\p{L}\p{N}_])(demo|test|testi)(?![\p{L}\p{N}_])/iu;      // the operators' own trials
const WEEK = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"];

// Rounded as Python's round(): a half to the even one, 22.5 kW to 22 there and here
export function even(v, digits = 0) {
  const up = v * 10 ** digits, low = Math.floor(up);
  // A half is a half only as the machine has it: 0.125 is, 1.005 isn't
  if (up - low === 0.5 && Number.isInteger(v * 8)) return (low % 2 ? low + 1 : low) / 10 ** digits;
  return +v.toFixed(digits);
}
const moment = text => (text && Date.parse(text) / 1000) || 0;
const words = text => (text || "").split(/\s+/).filter(Boolean).join(" ");

function power(c) {
  let watts = c.maxElectricPower || 0;
  // More than any AC plug gives: a slip, which its volts and amperes tell
  if (c.powerType !== "DC" && watts > 43500) watts = Math.min(watts, (c.maxVoltage || 0) * (c.maxAmperage || 0) * (c.powerType === "AC_3_PHASE" ? 3 : 1));
  const kw = watts / 1000;
  return even(kw, kw < 10 ? 1 : 0);
}
// As OpenStreetMap writes them, which mapshours.js reads; "" when they aren't told
function hours(times) {
  if (!times) return "";
  if (times.twentyFourSeven) return "24/7";
  const days = {};
  for (const r of times.regularHours || []) (days[r.weekday] ??= []).push(`${r.periodBegin}-${r.periodEnd}`);
  return Object.keys(days).length ? WEEK.map(d => `${d[0]}${d[1].toLowerCase()} ${days[d] ? days[d].sort().join(",") : "off"}`).join("; ") : "";
}
function station({ properties: p, geometry }) {
  const who = p.operator || {}, address = p.address || {}, details = who.details || {}, [lng, lat] = geometry.coordinates;
  const points = (p.evses || []).filter(e => !GONE.includes(e.id.slice(0, 6)))
    .map(e => [e.id, (e.connectors || []).map(c => [PLUGS[c.standard] || "other", power(c), c.tariffIds || []])]);
  return { name: words(p.name), operator: words(details.name || who.id), website: details.website || "", phone: p.helpPhone || "",
           street: words(address.street), postcode: address.postalCode || "", city: (address.city || "").trim(), lat, lng, hours: hours(p.openingTimes),
           points: points.filter(e => e[1].length) };
}
const most = s => Math.max(...s.points.flatMap(([, plugs]) => plugs.map(c => c[1])));
export const metres = (a, b) => Math.hypot((a.lng - b.lng) * 111320 * Math.cos(a.lat * Math.PI / 180), (a.lat - b.lat) * 110574);

// The stations of one place as one site, the strongest first, at the strongest's own point: [{ lat, lng, stations }]
function gather(stations) {
  const boss = stations.map((_, i) => i), cells = new Map(), size = 0.0015;
  const top = i => { while (boss[i] !== i) i = boss[i] = boss[boss[i]]; return i; };
  stations.forEach((s, i) => {
    const x = Math.floor(s.lng / size), y = Math.floor(s.lat / size);
    for (const dx of [-1, 0, 1]) for (const dy of [-1, 0, 1]) {
      for (const j of cells.get(`${x + dx} ${y + dy}`) || []) if (metres(s, stations[j]) <= SITE) boss[top(i)] = top(j);
    }
    const at = `${x} ${y}`;
    if (cells.has(at)) cells.get(at).push(i); else cells.set(at, [i]);
  });
  const sites = new Map();
  stations.forEach((s, i) => { const t = top(i); if (sites.has(t)) sites.get(t).push(s); else sites.set(t, [s]); });
  const by = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  return [...sites.values()].map(group => {
    group = group.map(s => [most(s), s]).sort(([m, a], [n, b]) => n - m || by(a.name, b.name) || a.lat - b.lat || a.lng - b.lng).map(([, s]) => s);
    return { lat: group[0].lat, lng: group[0].lng, stations: group };
  });
}

// What locations/all and tariffs/all answer → { sites, tariffs (by their ids, what mapstariff.js reads) }, or null when there is nothing in it
export function distil(locations, tariffs) {
  const stations = [];
  for (const f of locations.features) {
    try {
      const s = station(f);
      if (s.points.length && !TRIAL.test(s.name)) stations.push(s);
    } catch { /* one operator's slip doesn't take the rest away */ }
  }
  if (!stations.length) return null;
  const used = new Set(stations.flatMap(s => s.points.flatMap(([, plugs]) => plugs.flatMap(c => c[2])))), out = {};
  for (const t of tariffs.tariffs) {
    if (!used.has(t.id) || !/^[a-z]{3}$/i.test(t.currency ?? "")) continue;        // a price is of a currency
    out[t.id] = { currency: t.currency.toUpperCase(), type: t.type ?? null, taxIncluded: t.taxIncluded ?? null, elements: t.elements ?? null, minPrice: t.minPrice ?? null,
                  start: moment(t.startDateTime), end: moment(t.endDateTime) };
  }
  return { sites: gather(stations), tariffs: out };
}

// { point: [f free | t taken | x out of order | ? not known, when it last changed] }, those of an answer put in `states`
export function take(states, rows) {
  for (const s of rows) states[s.evseId] = [STATES[s.status] || "?", even(moment(s.lastUpdatedAt))];
  return states;
}
// Those of a feed that has gone silent aren't known: an old "free" is a drive for nothing
export function heard(states, now) {
  const newest = {};
  for (const p in states) { const feed = p.slice(0, 6); if (states[p][1] > (newest[feed] || 0)) newest[feed] = states[p][1]; }
  const dead = new Set(Object.keys(newest).filter(f => now - newest[f] > SILENT));
  if (!dead.size) return states;
  const out = {};
  for (const p in states) out[p] = dead.has(p.slice(0, 6)) ? ["?", states[p][1]] : states[p];
  return out;
}

// In the worker: { locations, tariffs } or { states }, the services' answers as they came, one question to a worker
if (typeof WorkerGlobalScope !== "undefined") {
  const json = body => JSON.parse(new TextDecoder().decode(body));
  onmessage = ({ data: d }) => {
    let out = null;
    try {
      if (d.states) { const page = json(d.states); out = { at: page.modifiedAt, states: take({}, page.statuses) }; }
      else out = distil(json(d.locations), json(d.tariffs));
    } catch { /* not what it should be: null */ }
    postMessage(out);
  };
}
