// The charging points for the map, the list and a card (#6021): plugins/maps/lib/chargers.py in the page's words, which say why
// each thing is so. maps_same_test.py runs both on the same data: change them together. Pure, so it runs in node.
// net: { sites, tariffs, states, read (the states), pricesRead } as mapsafirnet.js gives them.
import { even, metres, ZONE } from "./mapsafir.js";
import { clockAt, read as readHours } from "./mapshours.js";
import { brief, join, price } from "./mapstariff.js";

export const WORDS = { mcs: "MCS", ccs: "CCS", chademo: "CHAdeMO", type2: "Type 2", socket: "Household socket", other: "Other plug" };
export const KIND = "Charging point", GLYPH = "ev-charger", NEAR = 60;
// As the desktop's filter has them (app/Prefs.qml, Chargers.qml)
export const PLUGS = { "": "Any plug", ccs: "CCS", type2: "Type 2", chademo: "CHAdeMO" };
export const POWERS = { 0: "Any power", 50: "50 kW or more", 150: "150 kW or more" };

const fits = ([plug, kw], { plug: want, power }) => (!want || plug === want) && kw >= power;
const ANY = { plug: "", power: 0 };

function count(points, states) {
  const out = { total: 0, free: 0, taken: 0, broken: 0, unknown: 0, last: 0 }, names = { f: "free", t: "taken", x: "broken" };
  for (const point of points) {
    const [state, when] = states[point] || ["?", 0];
    out.total++;
    out[names[state] || "unknown"]++;
    out.last = Math.max(out.last, when);
  }
  return out;
}
// A site as a row, or null when nothing there fits
export function fit(site, states, filter = ANY) {
  const points = [];
  let kw = 0, free = 0;
  for (const s of site.stations) for (const [point, plugs] of s.points) {
    const mine = plugs.filter(c => fits(c, filter)).map(c => c[1]);
    if (!mine.length) continue;
    points.push(point);
    kw = Math.max(kw, ...mine);
    if (states[point]?.[0] === "f") free = Math.max(free, ...mine);
  }
  if (!points.length) return null;
  const n = count(points, states);
  return { lat: site.lat, lng: site.lng, kw, kw_free: free, state: n.free ? "free" : n.unknown ? "unknown" : n.taken ? "taken" : "broken", ...n };
}
const moment = when => ({ clock: clockAt(ZONE, when), at: when / 1000 });
const tariffsOf = (ids, tariffs) => ids.map(t => tariffs[t]).filter(Boolean);
export function priced(site, row, { tariffs }, filter, when) {
  const now = moment(when), kw = row.kw_free || row.kw;
  return brief(join(site.stations.flatMap(s => s.points.flatMap(([, plugs]) => plugs.filter(c => fits(c, { ...filter, power: kw }) && c[1] === kw)
    .map(c => price(tariffsOf(c[2], tariffs), now, c[1]))))));
}

export function named(site) {
  const s = site.stations[0], address = [s.street, `${s.postcode} ${s.city}`.trim()].filter(Boolean);
  return { id: "", name: s.name || s.operator || KIND, kind: KIND, glyph: GLYPH, lat: site.lat, lng: site.lng, address, full: address,
           brief: [s.street, s.city].filter(Boolean).join(", "), cc: "fi", zoom: 16, box: null };
}
export const mark = r => [r.lng, r.lat, r.kw_free || r.kw, r.state, r.free, r.total];
// Every site that fits, as marks
export const layer = (net, filter = ANY) => net.sites.map(s => fit(s, net.states, filter)).filter(Boolean).map(mark);

function groups(stations, states, tariffs, now) {
  const out = new Map();
  for (const s of stations) for (const [point, plugs] of s.points) for (const [plug, kw, ids] of plugs) {
    const key = `${plug} ${kw}`;
    if (!out.has(key)) out.set(key, { plug, kw, points: new Set(), costs: [] });
    const g = out.get(key);
    g.points.add(point);
    g.costs.push(price(tariffsOf(ids, tariffs), now, kw));
  }
  const order = Object.keys(WORDS);
  return [...out.values()].sort((a, b) => order.indexOf(a.plug) - order.indexOf(b.plug) || b.kw - a.kw)
    .map(g => ({ plug: g.plug, words: WORDS[g.plug], kw: g.kw, cost: join(g.costs), ...count(g.points, states) }));
}
export function siteAt(net, at, least = NEAR) {
  let best = null;
  for (const s of net.sites) { const off = metres(at, s); if (off <= least && (!best || off < best.off)) best = { s, off }; }
  return best?.s || null;
}
// All of the site at a point, or null: its place, its mark (whatever the filter leaves out), and by operator its plugs and prices
export function card(net, at, zones, when) {
  const site = siteAt(net, at);
  if (!site) return null;
  const now = moment(when), names = [...new Set(site.stations.map(s => s.operator).filter(Boolean))];
  const operators = (names.length ? names : [""]).map(name => {
    const mine = site.stations.filter(s => s.operator === name), times = new Set(mine.map(s => s.hours)), raw = times.size === 1 ? [...times][0] : "";
    const said = key => mine.find(s => s[key])?.[key] || "";
    return { name, website: said("website"), phone: said("phone"), hours: raw ? readHours(raw, "fi", site.lat, site.lng, zones, new Date(when)) : null,
             hours_differ: times.size > 1, plugs: groups(mine, net.states, net.tariffs, now), ...count(new Set(mine.flatMap(s => s.points.map(p => p[0]))), net.states) };
  });
  return { place: named(site), mark: mark(fit(site, net.states)), operators };
}

// Those of a part of the map ([west, south, east, north]) nearest a point first: { count (of all there), sites: [a place with its row] }
export function within(net, [west, south, east, north], at, filter, limit, when) {
  const all = [];
  for (const site of net.sites) {
    if (site.lat < south || site.lat > north || (west <= east ? site.lng < west || site.lng > east : site.lng < west && site.lng > east)) continue;
    const row = fit(site, net.states, filter);
    if (row) all.push({ site, row, off: metres(at, site) });
  }
  all.sort((a, b) => a.off - b.off);
  return { count: all.length, sites: all.slice(0, limit).map(({ site, row, off }) => (
    { ...named(site), ...row, price: priced(site, row, net, filter, when), metres: even(off) })) };
}
