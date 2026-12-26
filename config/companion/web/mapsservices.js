// Services in an area by their kind (#6021), kinds.json's: plugins/maps/lib/services.py in the page's words, which say why
// each thing is so. maps_same_test.py runs both on the same tiles and answers: change them together. What asks the services
// is given (`ask`), so it runs in node.
import { points } from "./mapsmvt.js";
import { glyphOf, kind as wordsOf } from "./mapsplace.js";
import { read as readHours } from "./mapshours.js";
import { even } from "./mapsafir.js";

export const LEVEL = 14, LISTED = 50;
// Tiles a search. The desktop's is 100, some 20 MB in a big city; this one goes over a phone's own connection
export const MOST = 40;
const AT_ONCE = 4;

function spot(lat, lng) {
  const n = 2 ** LEVEL, up = Math.max(-85.05, Math.min(85.05, lat)) * Math.PI / 180;
  return [Math.floor((lng + 180) / 360 * n), Math.max(0, Math.min(n - 1, Math.floor((1 - Math.asinh(Math.tan(up)) / Math.PI) / 2 * n)))];
}
// The tiles over west, south, east, north; over the date line too, where west is the greater
export function tilesOf([west, south, east, north]) {
  const [x1, y2] = spot(south, west), [x2, y1] = spot(north, east >= west ? east : east + 360), n = 2 ** LEVEL, out = new Map();
  for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) out.set(`${x % n} ${y}`, [x % n, y]);
  return [...out.values()];
}
// The services of a tile: [[id, tag, name, lat, lng]]
export function rowsOf(data, x, y, kinds, lang) {
  const tags = Object.fromEntries(kinds.flatMap(k => k.tags.map(t => [t.split("=")[1], t]))), out = [];
  for (const p of points(data, "poi", LEVEL, x, y)) {
    const tag = Object.hasOwn(tags, p.tags.subclass) && tags[p.tags.subclass], what = " NWR"[p.id % 10] || " ";       // as the map's map.js reads them
    if (tag && what !== " ") out.push([what + Math.floor(p.id / 10), tag, p.tags["name:" + lang] || p.tags.name || "", +p.lat.toFixed(6), +p.lng.toFixed(6)]);
  }
  return out;
}
const metres = (a, b) => {
  const across = ((a.lng - b.lng + 180) % 360 + 360) % 360 - 180;
  return Math.hypot((a.lat - b.lat) * 111320, across * 111320 * Math.cos(a.lat * Math.PI / 180));
};
function place([id, tag, name, lat, lng], start) {
  const [key, value] = tag.split("="), words = wordsOf(key, value);
  return { id, name: name || words, kind: words, glyph: key === "shop" ? "shopping-cart" : glyphOf(key, value), lat, lng, address: [], full: [], brief: "", cc: "",
           zoom: 16.5, box: null, metres: even(metres(start, { lat, lng })) };
}

// All of a kind (one of kinds) in a box, those nearest start ({ lat, lng }) first. ask(z, x, y): a tile's bytes
export async function area(kind, kinds, box, start, lang, ask) {
  const [west, south, east, north] = box, line = tilesOf(box), seen = new Set(), out = [];
  const one = async () => {
    for (let at; (at = line.shift());) {
      const data = await ask(LEVEL, ...at);
      let rows;
      try { rows = rowsOf(data, ...at, kinds, lang); } catch { throw new Error("The map service sent an unexpected answer."); }
      for (const r of rows) {
        const across = west <= east ? west <= r[4] && r[4] <= east : r[4] >= west || r[4] <= east;
        if (!kind.tags.includes(r[1]) || seen.has(r[0]) || !across || r[3] < south || r[3] > north) continue;
        seen.add(r[0]);
        out.push(place(r, start));
      }
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, one));
  return out.sort((a, b) => a.metres - b.metres || (a.id < b.id ? -1 : 1));       // the tiles come in any order: always the same list
}

// What is known of them besides, from mapsfind.js's many: { id: { street, hours, shut (not for the public) } }
export function more(places, known, zones, when = new Date()) {
  const out = {}, shown = {};
  for (const p of places) {
    const k = known[p.id];
    if (!k) continue;
    const at = `${k.cc} ${p.lat.toFixed(1)} ${p.lng.toFixed(1)} ${k.hours}`;         // many of a town have the same hours
    out[p.id] = { street: k.street, shut: ["private", "no"].includes(k.access),
                  hours: k.hours ? shown[at] ??= readHours(k.hours, k.cc, even(p.lat, 1), even(p.lng, 1), zones, when) : null };
  }
  return out;
}

// Those a text names, in English or Finnish: a whole word of theirs, or its beginning (the desktop's Services.qml)
export function namedKinds(kinds, text) {
  const t = text.toLowerCase();
  return kinds.filter(k => k.words.some(w => w === t || t.length > 3 && w.startsWith(t)));
}
