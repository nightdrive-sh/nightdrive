// The open route of the Maps view (#6114): its places in their order, how it is gone, the ways found and which of them is picked. The rules are the
// desktop's (plugins/maps/app/Route.qml, RoutePick.qml and RouteKeep.qml), and the places' and the charge's sums its own code (shared/).
// What it looks like is mapswaycard.js's, what a tap does mapswayview.js's, and who finds the ways mapswayask.js's.
// It is in memory alone: a route from where the device is must not be kept, and one to be kept has a name (mapsroutes.js).
import { data } from "./mapsdata.js";
import { ways } from "./mapswayask.js";

// A server started before these were shared hasn't got them: Maps works as it did, and a route says why it doesn't open
const [S, C] = await Promise.all([import("./shared/Stops.js"), import("./shared/Charge.js")]).catch(() => []);
export const ready = !!S;
export const Stops = S;

export const MOST = 8;                  // stops: valhalla.py's
export const MODES = ["car", "bike", "foot"];
const LAST = "nightdrive.maps.mode", REST_MS = 300;
const NEWS_S = 300;                     // seconds, or a twentieth of the way: less is no news (RouteKeep.least)
export const TWICE = "The same place can't be twice in a row";

// { places: [{ id, name, glyph, kind, lat, lng, now?, charge?, near?, planned? } or null …] (the start first, the end last; null: not picked yet), mode,
//   key (the saved one's), pick: { from, to, mode, hold } or null, start, winter (as saved), routes, index, base: the ways between two places alone,
//   others: whether those show, car, traffic, by, busy, trouble, trip }
let r = null, trips = 0, stop = null, rest = 0, host = { render() {}, found() {}, say() {} };
export const now = () => r;
export function begin(given) { host = given; }

const same = (a, b) => S.same(a, b);
export const whole = () => !!r && r.places.every(Boolean);
export const stops = () => r.places.slice(1, -1);
export const doc = () => r?.key ? data.routes.find(d => d.key === r.key) || null : null;
const point = p => ({ lat: p.lat, lng: p.lng });
const bare = p => ({ id: p.id || "", name: p.name, glyph: p.glyph || "", kind: p.kind || "", lat: p.lat, lng: p.lng,
  ...(p.now && { now: true }), ...(p.charge && { charge: p.charge }), ...(p.near && { near: p.near }), ...(p.planned && { planned: true }) });

function made(places, mode) {
  close();
  r = { places, mode, key: "", pick: null, start: null, winter: null, routes: [], index: 0, base: null, others: false, car: null, traffic: null, by: "", busy: false,
        trouble: "", trip: ++trips };
}
function usual() {
  if (MODES.includes(data.settings?.mode)) return data.settings.mode;
  try { const m = localStorage.getItem(LAST); return MODES.includes(m) ? m : "car"; } catch { return "car"; }
}
// To a place, or with none, to one picked first. On an open route it is the new destination
export function to(p) {
  if (!r) made([null, null], usual());
  r.key = "";
  if (p) {
    const left = S.joined([...r.places.slice(0, -1), bare(p)]);
    r.places = left.length > 1 ? left : [null, bare(p)];
  }
  ask();
}
// A saved one (lib/routestore.py), found anew
export function open(d) {
  made(d.places.map(bare), d.mode);
  Object.assign(r, { key: d.key, pick: d.pick || null, start: d.start ?? null, winter: d.start == null ? null : !!d.winter });
  ask();
}
// One closed, back as it was
export function resume(old) { close(); r = old; r.trip = ++trips; if (r.busy) return ask(); host.render(); seek(); }
export function close() { r = null; trips++; stop?.abort(); clearTimeout(rest); }

// Which place is asked for next: its index, or -1
export const missing = () => !r ? -1 : !r.places.at(-1) ? r.places.length - 1 : r.places.indexOf(null);
// Why p can't be the i:th, or (add) a new stop before the end; "" when it can
export function unfit(p, i, add = false) {
  const list = r.places.slice();
  list.splice(i, add ? 0 : 1, p);
  return S.apart(list) ? "" : list.length > 2 ? TWICE : "Start and destination can't be the same";
}
export function put(p, i, add = false) {
  const list = r.places.slice();
  list.splice(i, add ? 0 : 1, bare(p));
  order(list);
}
export const full = () => stops().length >= MOST;
export const fits = p => whole() && !full() && S.best(r.places, p, r.routes[r.index]) >= 0;
// A stop where it lengthens the way least; → its place among the route's
export function add(p) {
  const i = S.best(r.places, p, r.routes[r.index]) + 1;
  put(p, i, true);
  return i;
}
// → whether it went: a route is of two at least
export function drop(i) {
  const left = S.joined(r.places.filter((p, n) => n !== i));
  if (left.length < 2) return false;
  order(left);
  return true;
}
// → whether it could be there
export function move(from, to_) {
  const list = S.moved(r.places, from, to_);
  if (!S.apart(list)) return false;
  order(list);
  return true;
}
export function order(list) { r.places = list; ask(); }
// The one added away, where it is nearest to `at`: not when it is there no more often than before it was added, as those left are the user's own
export function dropNear(p, at, before) {
  const its = r.places.map((o, n) => n).filter(n => same(r.places[n], p)).sort((a, b) => Math.abs(a - at) - Math.abs(b - at));
  if (its.length > before.filter(o => same(o, p)).length) drop(its[0]);
}
// Its stops to charge at are these instead: [{ at: its place among all, old: it is there already, place, charge: { to, kw, lat, lng }, near }] (Route.chargeAt). places: without the one another takes the place of
export function chargeAt(list, places = r.places) {
  const all = places.map(p => p.charge ? { ...p, charge: undefined } : p);
  for (const s of list) all.splice(s.at, s.old ? 1 : 0, { ...(s.old ? all[s.at] : { planned: true, ...s.place }), charge: s.charge, ...(s.near && { near: s.near }) });
  order(all);
}
export const reverse = () => order(r.places.slice().reverse());
export const returnable = () => whole() && !full() && !same(r.places[0], r.places.at(-1));
export const goBack = () => order([...r.places, r.places[0]]);
export function go(mode) {
  if (mode === r.mode) return;
  r.mode = mode;
  try { localStorage.setItem(LAST, mode); } catch { /* private */ }
  ask();
}
// An address that came after its point was taken
export function rename(p, name) { if (r) r.places = r.places.map(o => o && same(o, p) && o.name === p.name ? { ...o, name } : o); }

// MARK: The way picked, which holds through what is put on the route after it (RoutePick)
const fitting = w => !!w && w.mode === r.mode && !!r.places[0] && same(w.from, r.places[0]) && r.places.slice(1).some(p => p && same(w.to, p));
export const held = () => fitting(r.pick) ? r.pick : null;
// Where the ways are to: of a route that comes back, the last place of the user's own before that
function goal() {
  const list = r.places, end = list.at(-1);
  return held()?.to || (!same(list[0], end) ? end : list.slice(1, -1).filter(p => !p.planned).pop() || null);
}
function known() {
  const b = r.base, g = whole() && goal();
  return b && g && b.mode === r.mode && same(b.from, r.places[0]) && same(b.to, g) ? b.routes : null;
}
function taken(list) {
  if (!held()) return 0;
  const own = JSON.stringify(r.pick.hold), i = list.findIndex(w => JSON.stringify(w.hold) === own);
  return i >= 0 ? i : r.base.held ?? 0;
}
// With stops there is one way through them, and the others are under it: { shown, list: [{ way, more: seconds beside the picked one }], trouble } or null.
// Not of a way the device found, which can't be kept to one
export function others() {
  if (!r.routes.length || r.by !== "computer" || !stops().length || !goal()) return null;
  const list = known();
  if (list?.length === 1) return null;
  const at = list ? taken(list) : 0;
  return { shown: r.others, trouble: r.otherTrouble || "", list: (list || []).map(w => ({ way: w, more: w.seconds - list[at].seconds })).filter((o, i) => i !== at) };
}
export function turnOthers() {
  r.others = !r.others;
  r.otherTrouble = "";
  host.render();
  return seek();
}
// The others, when they show and aren't known: as the fold opens, and again once the route goes elsewhere or otherwise
async function seek() {
  if (!r.others || known() || !others()) return;
  if (stop.signal.aborted) stop = new AbortController();        // the route was closed, and is back
  const mine = r, g = goal(), q = { places: [point(r.places[0]), point(g)], mode: r.mode, hold: held()?.hold || null, now: r.places.some(p => p.now) };
  try {
    const got = await ways(q, stop.signal);
    if (got.by !== "computer") throw new Error("Other ways need the computer, which doesn't answer.");
    if (mine === r) r.base = { from: q.places[0], to: q.places[1], mode: q.mode, routes: got.routes, held: got.held };
  } catch (e) { if (e.name !== "AbortError" && mine === r) r.otherTrouble = e.message; }
  if (mine === r) host.render();
}
// One of the ways between two places alone. The device's have nothing to be kept to by: the one on already leaves a pick of before be
export function choose(i) {
  const w = r.routes[i];
  if (!w || stops().length || !w.hold && i === r.index) return;
  r.index = i;
  r.pick = w.hold ? { from: point(r.places[0]), to: point(r.places.at(-1)), mode: r.mode, hold: w.hold } : null;
  host.render();
}
// One of the others in the picked one's place: the user's own stops stay, those to charge at were for the way that is left
export function takeOther(i) {
  const o = others()?.list[i], g = goal();
  if (!o?.way.hold) return;
  const own = stops().flatMap(p => !p.planned || same(p, g) ? [p] : p.near ? [bare(p.near)] : []);
  r.pick = { from: point(r.places[0]), to: point(g), mode: r.mode, hold: o.way.hold };
  r.others = false;
  order(S.joined([r.places[0], ...own, r.places.at(-1)]).map(p => p.charge ? { ...p, charge: undefined, planned: undefined } : p));
}

// MARK: Finding it

// Once the hand has rested: a way back and a change of mode after another are one request
export function ask() {
  stop?.abort();
  clearTimeout(rest);
  Object.assign(r, { routes: [], index: 0, trouble: "", otherTrouble: "", car: null, traffic: null, by: "", busy: whole() });
  if (r.busy) { stop = new AbortController(); rest = setTimeout(find, REST_MS, r, stop.signal); }
  host.render();
}
async function find(mine, signal) {
  const pick = held();
  let got;
  try { got = await ways({ places: r.places.map(point), mode: r.mode, hold: pick?.hold || null, now: r.places.some(p => p.now) }, signal); }
  catch (e) {
    if (signal.aborted) return;
    Object.assign(mine, { trouble: e.message, busy: false });
    return host.render();
  }
  if (signal.aborted) return;
  const { routes, car, traffic, by } = got, plain = !stops().length;
  // One the service has no more is let go of; the device's answer doesn't say
  const lost = by === "computer" && pick && (plain ? got.held == null : routes[0].free);
  if (lost) mine.pick = null;
  if (plain) mine.base = by === "computer" ? { from: point(mine.places[0]), to: point(mine.places.at(-1)), mode: mine.mode, routes, held: got.held } : null;
  Object.assign(mine, { routes, car, traffic, by, busy: false, index: plain && pick && !lost ? got.held ?? 0 : 0 });
  if (lost) host.say("The way you picked isn't available any more. This is the best one");
  host.found();
  if (r === mine && !signal.aborted) seek();
}

// MARK: What is told of it

// The user's electric car with the charge and the winter this route is counted with, or null
export const car = () => r.car && r.mode === "car" ? { ...r.car, start: r.start ?? r.car.start, winter: r.winter === null ? r.car.winter : r.winter ? r.car.extra : 0 } : null;
// What it has left at each place of a way (Charge.arrive), or null without one
export function charge(way = r.routes[r.index]) {
  const c = car();
  return c && way ? C.arrive(way, c, c.start, c.winter, r.places.map(p => p?.charge || null)) : null;
}
export const lasts = c => C.lasts(c, r.car.least_stop, r.car.least_end);
export const low = (percent, end) => C.low(percent, end ? r.car.least_end : Math.min(r.car.least_end, r.car.least_stop));
export const rough = metres => C.rough(metres);
export const seconds = way => way.seconds + (charge(way)?.charging || 0);
export const jams = () => r.traffic?.ways[r.index] || null;

// The route as it would be saved, or null: a place is missing, or is where the device happened to be
export const kept = () => !whole() || r.places.some(p => p.now) ? null
  : { places: r.places.map(bare), mode: r.mode, pick: held() && { from: point(r.pick.from), to: point(r.pick.to), mode: r.mode, hold: r.pick.hold } };
// What makes it that route. Names come after the places
const sign = d => JSON.stringify([d.mode, d.places.map(p => [p.lat.toFixed(5), p.lng.toFixed(5), p.charge ? [p.charge.to, p.charge.kw] : 0, p.near ? p.near.name : 0]), d.pick ? d.pick.hold : 0]);
export function altered() { const d = doc(), k = d && kept(); return !!d && (!k || sign(k) !== sign(d)); }
// How many seconds more it takes than when it was saved, 0 when that is no news
export function more() {
  const d = doc(), way = r.routes[r.index];
  if (!d?.way || !way || altered()) return 0;
  const by = way.seconds - d.way.seconds;
  return Math.abs(by) >= Math.max(NEWS_S, d.way.seconds / 20) ? by : 0;
}
// What a saved one has beside its places: the car's charge then, and how long it took
export function facts() {
  const d = doc(), way = r.routes[r.index], c = charge();
  return { ...(r.car ? { start: r.start ?? r.car.start, winter: r.winter ?? r.car.winter > 0 } : { start: d?.start ?? null, winter: d?.winter ?? null }),
           way: way ? { seconds: way.seconds, metres: way.metres } : null, enough: c ? lasts(c) : null };
}
// The name offered: both ends, or of one that comes back, the start and where it goes
export function title() {
  const from = r.places[0], end = r.places.at(-1), g = goal();
  const away = same(from, end) && g && r.places.find(p => same(p, g));
  return `${from.name} → ${away ? `${away.name} and back` : end.name}`.slice(0, 200);
}
