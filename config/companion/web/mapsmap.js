// The map in the Maps view (#6020): the desktop's own (plugins/maps/app/web, served under maps/), loaded as the view opens: 1.5 MB that
// nothing else needs. Its tiles come through mapsnet.js and are kept (mapscache.js): one of the map's present version is
// shown from here, one of an older version only when there is no connection.
import { store } from "./api.js";
import { glyphText } from "./glyph.js";
import { request } from "./mapsnet.js";
import { keep, kept } from "./mapscache.js";
import { lang } from "./mapsfind.js";
import * as M from "./shared/MapMath.js";

const LIGHT = "nightdrive.maps.light", VIEW = "nightdrive.maps.view";
const VERSION_MS = 24 * 3600 * 1000;       // how long the list of the map's tiles is good for
let maps = null, loading = null;
export const map = { view: null, light: localStorage.getItem(LIGHT) === "1", failed: false, some: false };

// tiles.openfreemap.org/planet/20261216_001001_pt/14/9331/4737.pbf: the version, and the tile
const TILE = /\/planet\/([^/]+)\/(\d+\/\d+\/\d+)\.pbf$/;
// The map asks for one tile for two of its zooms at once: one request does for both, and stops when neither wants it.
// It is there until its answer is kept, not only until it comes: one who looked for the tile just before that found none,
// and would fetch it again (#6133)
const going = new Map();
function once(url, signal, keeping) {
  let g = going.get(url);
  if (!g) {
    const end = new AbortController(), forget = () => { if (going.get(url) === g) going.delete(url); };
    g = { end, forget, wanted: 0, came: false };
    g.answer = request(url, { signal: end.signal });
    g.answer.then(async r => {
      g.came = true;
      if (good(r)) await keeping(r);
      forget();
    });
    going.set(url, g);
  }
  g.wanted++;
  signal.addEventListener("abort", () => { if (!--g.wanted && !g.came) { g.forget(); g.end.abort(); } }, { once: true });
  return g.answer;
}
const good = r => r.status === 200 || r.status === 204;
async function fetched({ url, type, fresh = false }, end) {
  const from = url.replace(/^kept:/, "https:"), m = TILE.exec(from), key = m ? m[2] : from;
  const old = await kept("tiles", key);
  if (old && !fresh && (m ? old.version === m[1] : Date.now() - old.at < VERSION_MS)) return given(old.data, type);
  const r = await once(from, end.signal, r => keep("tiles", key, r.body, m ? { version: m[1] } : {}));
  if (good(r)) return given(r.body.slice(0), type);         // a copy: the map hands it on to its worker, which empties it here
  if (old) return given(old.data, type);
  throw Object.assign(new Error(r.status ? `The map service returned an error (${r.status}).` : "Can't connect to the map service."), { status: r.status });
}
// A tile's bytes, for the services in it (mapsservices.js, #6021): the map's own, kept with them. end: an AbortController
const PLANET = "https://tiles.openfreemap.org/planet";
export async function tile(z, x, y, end) {
  const at = async fresh => {
    const { data } = await fetched({ url: PLANET, type: "json", fresh }, end);
    return (await fetched({ url: data.tiles[0].replace("{z}", z).replace("{x}", x).replace("{y}", y) }, end)).data;
  };
  // The list kept may be of a week whose tiles are gone
  try { return await at(false); } catch (e) { if (e.status !== 404) throw e; return at(true); }
}
const given = (data, type) => ({ data: type === "json" ? JSON.parse(new TextDecoder().decode(data)) : data });

const look = () => {
  const t = getComputedStyle(document.documentElement), of = name => t.getPropertyValue(name).trim();
  // warn: the traffic's disturbances' second colour, as the desktop's.
  // The free, taken, broken and unknown charging points': go, busy, stop and faint; the Dark ones on the light map
  return { light: map.light, ground: of("--bg"), primary: of("--primary"), text: of("--text"), go: of("--ok"), goDark: "#5d793e", busy: "#ebd05b", stop: of("--danger"), stopDark: "#aa5162", faint: of("--dim"), warn: of("--caution"), warnDark: "#8c6d41",
           font: "Inter", icons: "lucide", lang };
};

async function load(el, hear, wanted) {
  if (!document.querySelector("link[href='/maps/map.css']")) {
    const css = Object.assign(document.createElement("link"), { rel: "stylesheet", href: "/maps/map.css" });
    document.head.append(css);
    await new Promise(yes => { css.onload = css.onerror = yes; });       // marks.js measures the names
  }
  const [mod, worker] = await Promise.all([import("./maps/map.js"), fetch("/maps/vendor/maplibre-gl-worker.mjs").then(r => r.blob()),
    // the marks are drawn once, with whatever font there is by then
    ...["500 14px Inter", "600 14px Inter", "14px lucide"].map(f => document.fonts.load(f).catch(() => {}))]);
  if (!wanted()) return;           // closed meanwhile: another opening's map may be there already
  mod.addProtocol("kept", fetched);
  mod.begin(el, hear, URL.createObjectURL(new Blob([worker], { type: "text/javascript" })),
            { transformRequest: url => ({ url: url.replace(/^https:/, "kept:") }) });
  maps = mod.maps;
}

export const keptView = () => { try { return M.valid(JSON.parse(localStorage.getItem(VIEW))); } catch { return null; } };
// Where a first start opens: Home, else the time zone's city, as the desktop
export function firstView(home, zones) {
  if (home) return { lng: home.lng, lat: home.lat, zoom: 13 };
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone, at = Object.values(zones || {}).flat().find(z => z[0] === zone);
  return at ? { lat: at[1], lng: at[2], zoom: 10 } : { lng: 15, lat: 52, zoom: 3.5 };
}

// Where the device was found (mapshere.js), until the map rests elsewhere: the view that shows it isn't kept, so Maps opens next
// where it was before, as the desktop's does
let went = null, size = null, unkept = 0;
function keepView() {
  clearTimeout(unkept);
  unkept = 0;
  if (!went) try { localStorage.setItem(VIEW, JSON.stringify(map.view)); } catch { /* full */ }
}
function moved(still) {
  if (went && still) {
    const o = M.offset(map.view, went.lng, went.lat);
    if (Math.abs(o.x) > size.wide / 2 || Math.abs(o.y) > size.high / 2) went = null;
  }
  clearTimeout(unkept);
  unkept = setTimeout(keepView, 500);
}

let shown = 0;           // which opening of the map this is: one closed while it loaded isn't started
export async function show(el, view, hear) {
  const mine = ++shown;
  map.failed = map.some = false;
  map.view = view;
  went = null;
  await load(el, said => {
    if (mine !== shown) return;
    if (said.view) {
      map.view = said.view;
      moved(said.still);
    }
    if (said.tiles) { map.some = true; map.failed = false; }
    if (said.error) map.failed = true;
    hear(said);
  }, () => mine === shown);
  if (mine !== shown) return false;
  maps.start(look(), view);
  return true;
}
export function close() {
  shown++;
  maps?.end();
}
// Tiles that failed aren't asked for again by themselves: the map anew, where it was
export function again() {
  maps?.end();
  map.failed = map.some = false;
  maps?.start(look(), map.view);
}
export function setLight(on) {
  map.light = on;
  try { localStorage.setItem(LIGHT, on ? "1" : ""); } catch { /* private */ }
  maps?.restyle(look());
}
// The desktop's theme changed (the state's): the map is in its colours
let last = "";
store.listeners.push(() => queueMicrotask(() => {
  const now = JSON.stringify(look());
  if (last && now !== last) maps?.restyle(look());
  last = now;
}));

export const pin = at => maps?.pin(at && { lng: at.lng, lat: at.lat });
export const marks = list => maps?.marks(list.map(p => ({ key: p.key, name: p.name, glyph: glyphText(p.glyph) || glyphText("star"), lng: p.lng, lat: p.lat })));
// The services searched for and the charging points (mapsnear.js), as the map's `maps` takes them: services, service, chargers, charger;
// where the device is (mapshere.js): here; and the traffic's disturbances (mapstraffic.js): traffic, incident
export const layer = (name, given) => maps?.[name](given);
export const go = view => maps?.go(view, 400, 1);
export const jump = view => maps?.go(view, 0, 1);
export const picked = key => maps?.picked(key || "");
// To a place, its middle where the card isn't: `cover` is what lies over the map, px { left, foot, top }
export function toPlace(p, { wide, high }, cover, ms = 1200) {
  const v = M.placeView(p, Math.max(120, wide - cover.left - 60), Math.max(120, high - cover.foot - 120), map.view);
  if (v) maps?.go(beside(v, cover), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms, 1);
}
// To the whole of a box [west, south, east, north]. here: where the device is, when that is in it: then the view isn't kept, as toHere's
export function toBox(box, { wide, high }, cover, here = null) {
  const v = M.boxView(box, Math.max(120, wide - cover.left - 90), Math.max(120, high - cover.foot - (cover.top || 0) - 110));
  if (!v) return;
  if (here && unkept) keepView();
  maps?.go(beside({ ...v, zoom: Math.min(v.zoom, 16) }, cover), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1200, 1);
  if (here) { went = here; size = { wide, high }; }
}
// To where the device is, the whole of what it is sure of in sight, as the desktop's MapView.toHere; → the view there.
// most: no closer than this
export function toHere(at, { wide, high }, cover, most) {
  const up = Math.max(at.accuracy, 100) / 111320, side = up / Math.max(0.01, Math.cos(at.lat * Math.PI / 180));
  const v = M.boxView([at.lng - side, at.lat - up, at.lng + side, at.lat + up], Math.max(120, wide - cover.left - 60), Math.max(120, high - cover.foot - 120));
  if (!v) return null;
  if (unkept) keepView();          // the user's own view, whose moment hadn't come
  const to = beside({ ...v, zoom: Math.min(v.zoom, most) }, cover);
  maps?.go(to, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1600, 1);
  went = at;                       // after: the move first ends the one before, which rests somewhere else
  size = { wide, high };
  return to;
}
const beside = (v, cover) => M.pan(v, -cover.left / 2, (cover.foot - (cover.top || 0)) / 2);
// A point tapped stays where it is, unless the card comes over it, or it is a list's and the map has been moved off it
export function clear(at, { wide, high }, cover) {
  const o = M.offset(map.view, at.lng, at.lat);
  const x = o.x + wide / 2, y = o.y + high / 2;
  if (x < cover.left + 24 || x > wide - 24 || y < 24 || y > high - cover.foot - 24) {
    maps?.go(beside({ lng: at.lng, lat: at.lat, zoom: map.view.zoom }, cover), 400, 1);
  }
}
