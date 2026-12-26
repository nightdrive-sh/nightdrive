// What the map services' answers are as places (#6020), as the desktop's Maps makes them: { id, name, kind, glyph, lat, lng, address,
// full, brief, cc, zoom, box } and, from Nominatim, { details }. The same as plugins/maps/lib/osmplace.py, photon.py and
// nominatim.py, with the words from the same osmwords.json: a place found here and there is one place, saved the same.
// maps_same_test.py runs both on the same answers: change them together. Pure, so it runs in node.
import { read as readHours } from "./mapshours.js";

let words = null;
export function setWords(given) { words = given; }          // osmwords.json, before anything else here

const has = (set, key) => Object.prototype.hasOwnProperty.call(set, key);
const upper = text => text.slice(0, 1).toUpperCase() + text.slice(1);

export function kind(key, value, tags = {}, level = "") {
  if (key === "railway" && ["station", "halt", "stop"].includes(value)) return tags.station === "subway" || tags.subway ? "Metro station" : "Railway station";
  if (has(words.kinds, `${key}=${value}`)) return words.kinds[`${key}=${value}`];
  if (key === "highway") return "Street";
  if (key === "boundary" && level) value = level;
  let word = (value === "yes" || value === "" ? key : value).replaceAll("_", " ");
  if (key === "shop" && !words.shops.includes(value)) word += " shop";
  word = upper(word);
  return has(words.old_kinds, word) ? words.old_kinds[word] : word;
}
export const glyphOf = (key, value) => (has(words.glyphs, value) && words.glyphs[value]) || (has(words.key_glyphs, key) && words.key_glyphs[key]) || "map-pin";

const numberFirst = parts => words.number_first.includes(parts.cc);
export function street(parts) {
  const s = parts.street || "", n = parts.number || "";
  if (!s) return "";
  return (numberFirst(parts) ? `${n} ${s}` : `${s} ${n}`).trim();
}
// An address as on an envelope, without what the name says already
export function lines(parts, name = "") {
  let city = parts.city || "", code = parts.postcode || "";
  if (city === name) { city = parts.state || ""; code = ""; }
  const town = (numberFirst(parts) ? `${city} ${code}` : `${code} ${city}`).trim(), s = street(parts), out = [];
  for (const line of [s, s ? "" : parts.district || "", town, parts.country || ""]) if (line && line !== name && !out.includes(line)) out.push(line);
  return out;
}
// A row's second line: enough to tell two of the same name apart
export function brief(parts, name = "") {
  const s = street(parts), city = parts.city || "", out = [];
  const want = s ? [s, city] : [parts.district || "", city, !city || city === name ? parts.state || "" : "", parts.country || ""];
  for (const w of want) if (w && w !== name && !out.includes(w)) out.push(w);
  return out.join(", ");
}

const PLAIN = ["yes", "house", "residential", "apartments", "detached", ""];
const spotName = (lat, lng) => `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
export function place(type, id, key, value, name, parts, lat, lng, { level = "", tags = {}, box = null } = {}) {
  const title = name || street(parts) || parts.district || parts.city || parts.country || spotName(lat, lng);
  const address = !name && !!street(parts) && !!parts.number && PLAIN.includes(value);
  return {
    id: type && id ? type.slice(0, 1).toUpperCase() + id : "", name: title, kind: address ? "Address" : kind(key, value, tags, level),
    glyph: glyphOf(key, value), lat, lng, address: lines(parts, title),
    full: lines({ ...parts, street: parts.street || (key === "highway" ? name : "") }), brief: brief(parts, title), cc: parts.cc || "",
    zoom: has(words.zooms, level) ? words.zooms[level] : 16.5, box: has(words.zooms, level) ? box : null,
  };
}

// "60.17, 24.94" as a point, else null
export function coordinates(text) {
  const m = /^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/.exec(text);
  if (!m || !text.includes(".")) return null;
  const lat = +m[1], lng = +m[2];
  return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? { lat, lng } : null;
}
export function spot(lat, lng, name = "") {
  const at = spotName(lat, lng);
  return { id: "", name: name || at, kind: "Dropped pin", glyph: "map-pin", lat, lng, address: name ? [at] : [], full: [at], brief: name ? at : "", cc: "",
           zoom: 16, box: null };
}

// Photon ------------------------------------------------------------------------------------------------------------------
// A station's doors and platforms have its name too, and would fill the list before the next place of that name
const PARTS = ["subway_entrance", "train_station_entrance", "platform", "stop", "stop_position", "elevator"];
function found(f) {
  const p = f.properties, [lng, lat] = f.geometry.coordinates;
  let level = p.type || "";
  if (!["place", "boundary", "highway"].includes(p.osm_key)) level = "";          // a district's own station is no district
  const parts = { street: p.street, number: p.housenumber, district: p.district || p.locality, city: p.city || p.county, state: p.state,
                  postcode: p.postcode, country: p.country, cc: (p.countrycode || "").toLowerCase() };
  const b = p.extent;       // west, north, east, south
  return place(p.osm_type || "", p.osm_id, p.osm_key || "", p.osm_value || "", p.name || "", parts, lat, lng,
               { level: level === "house" ? "" : level, box: b ? [b[0], b[3], b[2], b[1]] : null });
}
export function fromPhoton(answer, limit) {
  const out = [], last = [], seen = new Set();
  for (const f of answer.features || []) {
    let one;
    try { one = found(f); } catch { continue; }
    const same = JSON.stringify([one.name, one.kind, one.brief]);
    if (seen.has(same)) continue;
    seen.add(same);
    (PARTS.includes(f.properties.osm_value) ? last : out).push(one);
  }
  return [...out, ...last].slice(0, limit);
}

// Nominatim ---------------------------------------------------------------------------------------------------------------
const first = (d, ...keys) => keys.map(k => d[k]).find(Boolean) || "";
// A tag's values, "a;b" as two, each once, whichever of its names it is under
function list(tags, ...keys) {
  const out = [];
  for (const k of keys) for (const w of (tags[k] || "").split(";").map(v => v.trim())) if (w && !out.includes(w)) out.push(w);
  return out;
}
// A web address one can open, "" for anything else a tag may hold
export function website(text) {
  if (!/^[a-z][a-z0-9+.-]*:/i.test(text) || /^[\p{L}\p{N}_.-]+:\d+(\/|$)/u.test(text)) text = "https://" + text;
  return /^https?:\/\/[^\s/?#@]+\.[^\s@/?#]+([/?#]\S*)?$/i.test(text) ? text : "";
}
function details(tags, cc, lat, lng, zones, now) {
  const cuisine = list(tags, "cuisine").map(c => c.replaceAll("_", " ")).join(", ");
  return {
    hours: readHours(tags.opening_hours || "", cc, lat, lng, zones, now),
    phones: list(tags, "phone", "contact:phone", "contact:mobile").slice(0, 3),
    website: list(tags, "website", "contact:website", "url").map(website).find(Boolean) || "",
    email: list(tags, "email", "contact:email").find(e => /^[^\s@?&]+@[^\s@?&]+$/.test(e)) || "",
    wheelchair: ["yes", "limited", "no"].includes(tags.wheelchair) ? tags.wheelchair : "",
    wifi: ["wlan", "yes", "wifi"].includes(tags.internet_access),
    cuisine: upper(cuisine), description: tags.description || "",
  };
}
// zones: zones.json, for whether it is open now
export function fromNominatim(d, zones, now = new Date()) {
  const a = d.address || {}, tags = d.extratags || {};
  const parts = { street: first(a, "road", "pedestrian", "footway", "square", "place"), number: a.house_number,
                  district: first(a, "neighbourhood", "suburb", "quarter", "city_district"),
                  city: first(a, "city", "town", "village", "hamlet", "municipality", "county"), state: a.state, postcode: a.postcode,
                  country: a.country, cc: a.country_code || "" };
  const key = d.category || "", [s, n, w, e] = d.boundingbox.map(Number);
  const one = place(d.osm_type || "", d.osm_id, key, d.type || "", d.name || "", parts, +d.lat, +d.lon,
                    { level: ["place", "boundary", "highway"].includes(key) ? d.addresstype || "" : "", tags, box: [w, s, e, n] });
  return { ...one, details: details(tags, one.cc, one.lat, one.lng, zones, now) };
}
// Of several places only what the services' list tells (#6021): { id: { hours (as written), cc, street, access } }
export function fromMany(found) {
  const out = {};
  for (const d of found) {
    const a = d.address || {}, tags = d.extratags || {}, cc = a.country_code || "";
    out[(d.osm_type || " ").slice(0, 1).toUpperCase() + d.osm_id] = { hours: tags.opening_hours || "", cc, access: tags.access || "",
      street: street({ street: first(a, "road", "pedestrian", "footway", "square", "place"), number: a.house_number, cc }) };
  }
  return out;
}
