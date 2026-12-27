// Services near what the map shows, and the charging points, in the Maps view (#6021), as the desktop's Services.qml and
// ServiceList.qml: all of a kind as marks on the map, the nearest in a list, a sheet over the map's foot on a phone and at the
// left where there is room. One at a time, as there is one sheet. The services are asked for when a kind is picked or the
// area is searched again, never as the map moves (mapsservices.js); the charging points are all known (mapscharging.js).
import { esc } from "./api.js";
import { glyph, glyphText } from "./glyph.js";
import { hhmm } from "./region.js";
import { data } from "./mapsdata.js";
import * as find from "./mapsfind.js";
import * as M from "./mapsmap.js";
import * as C from "./mapscharging.js";
import { here } from "./mapshere.js";
import { area, LEVEL, LISTED, more, MOST, namedKinds } from "./mapsservices.js";
import * as G from "./shared/MapMath.js";
import * as H from "./shared/Hours.js";

const AGE_MS = 60000;           // open turns to closed as time goes
export let kinds = [];          // kinds.json: [{ id, label, glyph, tags, words }]
let n = null;                   // what is searched for: { kind, folded, openOnly, found, known, more, searched, trouble, moreTrouble, busy, stop }
let host = null, timer = 0;     // host: { render, pick, size(): { wide, high }, cover(): { left, foot } }

export async function load() { if (!kinds.length) kinds = await (await fetch("/maps/kinds.json")).json(); }
export const on = () => !!n;
export const kindOf = () => n?.kind.id || "";
const charging = () => !!n && !n.kind.tags.length;
export const named = text => namedKinds(kinds, text);

export function begin(kind, given) {
  close();
  host = given;
  n = { kind, folded: false, openOnly: false, found: null, known: {}, more: {}, searched: null, trouble: "", moreTrouble: "", busy: false, stop: null };
  if (charging()) return host.render();
  timer = setInterval(() => { if (n?.found) { tellMore(); host.render(); } }, AGE_MS);
  host.render();          // the sheet is there, and what it covers known
  search();
}
export function close() {
  n?.stop?.abort();
  n = null;
  clearInterval(timer);
}

// MARK: The search

const tooWide = () => { const { wide, high } = host.size(); return G.tiles(M.map.view, wide, high, LEVEL) > MOST; };
const moved = () => { const { wide, high } = host.size(); return !charging() && !!M.map.view && !n.busy && (!n.searched || G.beyond(M.map.view, n.searched, wide, high)); };
// What "near" is counted from: the device, once it has been found and while the map shows it, as the desktop
function from(view) {
  const at = here(), { wide, high } = host.size(), o = at && !at.rough ? G.offset(view, at.lng, at.lat) : null;
  return o && Math.abs(o.x) < wide / 2 && Math.abs(o.y) < high / 2 ? { lat: at.lat, lng: at.lng, you: at } : middle(view);
}
// A list found before stays as it was once the device's place has gone from the map
const byDistance = you => `by distance from ${!you ? "the map's middle" : you === here() ? "you" : "where you were"}`;
export const mine = () => !!M.map.view && !!from(M.map.view).you;
// Else the middle of what the sheet leaves of the map at its highest (maps.css). Not by its height now,
// which its rows change: they would come in another order as one falls away
const SHEET = 0.46;
function middle(view) { const { left } = host.cover(); return G.pan(view, left / 2, left ? 0 : -host.size().high * SHEET / 2); }

async function search(there) {
  const mine = n, view = there || M.map.view, { wide, high } = host.size();
  mine.stop?.abort();
  Object.assign(mine, { trouble: "", moreTrouble: "", found: null, searched: null, busy: false });
  if (!view || G.tiles(view, wide, high, LEVEL) > MOST) return host.render();
  const start = from(view), stop = mine.stop = new AbortController(), gone = () => stop.signal.aborted || n !== mine;
  mine.busy = true;
  mine.searched = { ...view, wide, high };
  host.render();
  try {
    await find.words();
    const found = await area(mine.kind, kinds, G.box(view, wide, high), start, find.lang, (z, x, y) => M.tile(z, x, y, stop));
    if (gone()) return;
    Object.assign(mine, { found, you: start.you, known: {}, more: {}, busy: false });
    host.render();
    await hours(mine, stop);
  } catch (e) {
    if (gone()) return;
    if (mine.found) mine.moreTrouble = e.message; else mine.trouble = e.message;
    stop.abort();                       // the other tiles
    mine.busy = false;
  }
  host.render();
}
// What is known of the nearest besides
async function hours(mine, stop) {
  if (!mine.found.length) return;
  const got = await find.many(mine.found.slice(0, LISTED).map(p => p.id), { signal: stop.signal });
  if (stop.signal.aborted || n !== mine) return;
  mine.known = got.known;
  mine.moreTrouble = got.trouble;
  tellMore();
  host.render();
}
// What failed, once more: by its button, and as the connection comes back
export function again() {
  if (charging() || !n) return C.again();
  if (n.trouble) return search(n.searched);
  if (n.moreTrouble) hours(n, n.stop.signal.aborted ? n.stop = new AbortController() : n.stop).catch(() => {});
}
const tellMore = () => { n.more = more(n.found.slice(0, LISTED), n.known, find.zonesNow()); };
// The area shown, from as near as a search takes
function searchHere() {
  const v = { ...M.map.view }, { wide, high } = host.size(), far = tooWide();
  while (G.tiles(v, wide, high, LEVEL) > MOST && v.zoom < LEVEL) v.zoom += 0.25;
  if (far) M.go(v);
  search(v);
}

// The device was found, and the map is on its way to it (view): a list open looks there, as its button was pressed for it
export function located(view) { if (n && !charging() && view && !here()?.rough) search(view); }

// Each with what is known of it. near: one of the nearest, whose hours were asked for: another isn't let in as one falls away
function places() {
  return (n.found || []).map((p, i) => {
    const m = n.more[p.id];
    return { ...p, near: i < LISTED, ...(m && { ...m, told: true, open: m.hours?.now ? m.hours.now.open : undefined }) };
  }).filter(p => !p.shut && !(n.openOnly && p.open === false));
}
const markOf = p => [p.lng, p.lat, p.open === true ? "open" : p.open === false ? "closed" : "unknown", p.name, p.id];
// As a place, without what is only a row's
const bare = ({ metres, street, hours, shut, open, told, near, ...p }) => ({ ...p, brief: street || "" });

// MARK: The map's

let pushed = {};
export function forget() { pushed = {}; }             // the map was made anew
function push(name, given) {
  const key = given === null ? "null" : name === "chargers" ? given : JSON.stringify(given);        // thousands of them, the same list while nothing changed
  if (pushed[name] === key) return;
  pushed[name] = key;
  M.layer(name, given);
}
// The open route's suggested stops (mapssuggest.js), while there is no list: { services, service, chargers, charger, at: the picked one } or null
let lent = null;
export function lend(given) { lent = given; }
// → whether the picked place has a mark of its own among these
export function draw(place) {
  if (!n && lent) {
    for (const k of ["services", "service", "charger"]) push(k, lent[k]);
    push("chargers", lent.chargers);
    return !!place && place.lat === lent.at.lat && place.lng === lent.at.lng;
  }
  const all = n && !charging() ? places() : [], one = place?.id && all.length ? n.found.find(p => p.id === place.id) : null;
  const service = one ? markOf(all.find(p => p.id === one.id) || one) : null, charger = charging() ? C.markOf(place) : null;
  push("services", n && !charging() ? { glyph: glyphText(n.kind.glyph), marks: all.map(markOf) } : null);
  push("service", service);
  push("chargers", charging() ? C.marks() : null);
  push("charger", charger);
  return !!(service || charger);
}
// A tap on one of them; → whether it was one
export function heard(said) {
  if (!n) return false;
  const p = said.service ? n.found?.find(q => q.id === said.service) : said.charger ? C.placeAt(said.charger) : null;
  if (p) host.pick(said.service ? bare({ ...p, ...n.more[p.id] }) : p);
  return !!p;
}

// MARK: The sheet

const far = metres => G.distance(metres, !!data.settings?.imperial);
const hoursWords = p => !p.told ? "" : !p.hours ? "Hours unknown" : p.hours.now ? H.words(p.hours, hhmm) : "Hours on its card";
const row = (at, g, cls, name, metres, under) => `<button class="af-item" ${at}>${glyph(g, cls)}<span class="af-t"><b>${esc(name)}</b><span>${under || "&nbsp;"}</span></span><em class="mn-far">${far(metres)}</em></button>`;

function servicesHtml() {
  const all = places(), list = all.filter(p => p.near), count = all.length;
  const words = n.trouble || (n.busy ? "Searching…" : !n.found ? "The area is too large. Zoom in to search."
    : !count ? (n.openOnly && n.found.length ? "All of them are closed now." : "None here. Move the map or zoom out, and search again.")
    : !list.length ? `The nearest ${LISTED} are closed now. The map has ${count} more, whose hours weren't looked up.`
    : `${count > list.length ? `The nearest ${list.length} of ${count}` : `${count} found`}, ${byDistance(n.you)}`);
  return { count: n.found ? count : -1, words, bad: !!n.trouble, more: n.moreTrouble && `Opening hours didn't load. ${n.moreTrouble}`,
    rows: list.map(p => row(`data-service="${p.id}"`, p.glyph, "", p.name + (p.name === p.kind && p.street ? `, ${p.street}` : ""), p.metres,
      `<span class="${p.open === true ? "mn-free" : p.open === false ? "mn-none" : ""}">${esc(hoursWords(p))}</span>`)).join("") };
}
function chargingHtml() {
  const { wide, high } = host.size(), view = M.map.view, { net, trouble, slow } = C.points, start = view && from(view), got = view && C.inView(view, wide, high, start, LISTED);
  const count = got ? got.count : -1;
  const words = !net ? trouble || (slow ? "Loading charging points…" : "") : !got ? "" : !count ? C.abroad(view, wide, high) || "None here. Move the map or zoom out."
    : `${count > got.sites.length ? `The nearest ${got.sites.length} of ${count}` : `${count} here`}, ${byDistance(start.you)}`;
  return { count, words, bad: !net && !!trouble, more: net ? trouble : "",
    rows: (got?.sites || []).map(p => row(`data-charger="${p.lat},${p.lng}"`, p.glyph, `mn-${p.state}`, p.name, p.metres, C.rowWords(p))).join("") };
}
export function html() {
  const ev = charging(), s = ev ? chargingHtml() : servicesHtml();
  return `<div class="mn-top"><div class="mv-grip"></div>
    <div class="mn-head"><button class="mn-title" data-near="fold" aria-expanded="${!n.folded}">${glyph(n.kind.glyph)}<b>${esc(n.kind.label)}</b>${s.count >= 0 ? `<span>${s.count}</span>` : ""}</button>
      <button class="af-tool" data-near="close" aria-label="Close ${esc(n.kind.label)}">${glyph("x")}</button></div>
    ${ev ? C.filterHtml() : `<div class="mn-opts"><button class="pill mn-opt${n.openOnly ? " on" : ""}" data-near="open" aria-pressed="${n.openOnly}">${glyph(n.openOnly ? "check" : "clock")}<span>Open now</span></button></div>`}</div>
    <div class="mn-rows">${s.words ? `<p class="mn-said${s.bad ? " bad" : ""}">${esc(s.words)}</p>` : ""}${s.more ? `<p class="mn-said bad">${esc(s.more)}</p>` : ""}${s.bad || s.more ? `<button class="pill mn-again" data-near="again">${glyph("rotate-cw")}<span>Try again</span></button>` : ""}${s.rows}</div>`;
}
export const folded = () => !!n?.folded;
export function fold(yes) { if (n) { n.folded = yes; host.render(); } }
// The button over the map once it shows what hasn't been searched, "" when there is none
export const areaHtml = () => n && moved() ? `${glyph(tooWide() ? "zoom-in" : "search")}<span>${tooWide() ? "Zoom in to search" : "Search this area"}</span>` : "";

// A tap in the sheet or on the map's button; → whether it was one of these
export function click(target) {
  const at = name => target.closest(`[data-${name}]`)?.dataset[name], what = at("near");
  if (at("service")) return heard({ service: at("service") });
  if (at("charger")) { const [lat, lng] = at("charger").split(",").map(Number); return heard({ charger: { lat, lng } }); }
  if (what === "fold") fold(!n.folded);
  if (what === "open") { n.openOnly = !n.openOnly; host.render(); }
  if (what === "area") searchHere();
  if (what === "again") again();
  if (what === "power" || what === "plug") C.choose(what);
  if (what === "close") { close(); host.render(); }
  return !!what;
}
