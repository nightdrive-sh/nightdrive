// A charger the open route stops at in the Maps view (#6142), as the window has it (ChargeStops.qml, ChargeTile.qml): opened by its row or its letter on
// the map, it can be changed to another between the same stops, or removed. As in ChargeSwap.qml, the others are found with the route without it, and
// the one picked goes on the route only once it is known to get there. One still only suggested is mapssuggest.js's; the plan and the user's wishes are
// too. The card is mapsstopcard.js's.
import { mark } from "./mapschargers.js";
import { nowAt, placeAt } from "./mapscharging.js";
import * as S from "./mapssuggest.js";
import { AWAY, told } from "./mapswayask.js";
import * as W from "./mapsway.js";

// A server started before it was shared hasn't got it: a tap on the row asks for another place then
const Rules = await import("./shared/Suggest.js").catch(() => null);
const AC = 11, DC = 20;          // kW, the least the car stops at: chargeplan.py's
const same = (p, q) => W.Stops.same(p, q);
export const spot = p => Rules ? Rules.spot(p) : p;

// { trip: the route's, at: where the charger is, i: its place among the route's, around: the route `others` are for, others (chargeswap.py's rows, or null: not asked), listed: they show, busy: "",
//   "change" or "pick", end } or null
let a = null, host = { render() {}, toast() {}, undo() {}, show() {} };
export function begin(given) { host = given; }
export function close() { a?.end?.abort(); a = null; }

// Whether the i:th place is one: with the car's charge known, or the route still being found, which tells it
export function is(i) {
  const r = W.now();
  return !!Rules && !!r?.places[i]?.charge && i > 0 && i < r.places.length - 1 && r.mode === "car" && (r.busy || !!r.car);
}
const opened = (p, i) => ({ trip: W.now().trip, at: spot(p), i, around: "", others: null, listed: false, busy: "", end: null });
export function open(i) {
  if (!is(i)) return;
  close();
  a = opened(W.now().places[i], i);
  host.render();
  host.show(a.at);
}
// The open one, while the route has it. There and back it may be there twice: the nearest to where it was is it
export function now() {
  if (!a) return null;
  const r = W.now(), its = r?.trip !== a.trip ? [] : r.places.map((p, i) => i).filter(i => is(i) && same(spot(r.places[i]), a.at));
  if (!its.length) { close(); return null; }
  a.i = its.reduce((best, i) => Math.abs(i - a.i) < Math.abs(best - a.i) ? i : best);
  if ((a.others || a.busy) && a.around !== S.around()) { a.end?.abort(); Object.assign(a, { others: null, listed: false, busy: "" }); }
  return a;
}
// As it is on the route and now: { name, kw, near, arrive, leave, seconds, metres, state … }, what isn't known null
export function stop() {
  const r = W.now(), { i, at } = now(), p = r.places[i], c = W.charge(), way = r.routes[r.index], plug = r.car?.plug || "";
  return { state: "", free: 0, total: 0, brief: "", price: "", ...nowAt(at, plug, plug === "type2" ? AC : DC), ...at, name: p.name, near: p.near, kw: p.charge.kw, leave: Math.round(p.charge.to),
           arrive: c?.at[i] ?? null, seconds: c?.there?.[i]?.seconds ?? null, metres: way ? way.parts.slice(0, i).reduce((sum, part) => sum + part.metres, 0) : null };
}
// Nothing is changed while the route is being found
export const ready = () => !!S.around();
export const details = () => placeAt(a.at) || { ...Rules.bare(W.now().places[a.i]), id: "", kind: "Charging point", glyph: "ev-charger", address: [], full: [], brief: "", cc: "", zoom: 16, box: null, ...a.at };

// MARK: Another in its place

const without = () => W.now().places.filter((p, n) => n !== a.i);
const asked = () => ({ ...S.route(W.now()), places: S.given(without()), way: 0 });
async function run(busy, work) {
  const mine = a, end = new AbortController();
  Object.assign(mine, { busy, end, around: S.around() });
  host.render();
  let out;
  try { out = { got: await work(end.signal) }; } catch (e) { out = { why: e.message === AWAY ? "Changing a charger needs your computer, which doesn't answer." : e.message }; }
  if (end.signal.aborted || now() !== mine || end.signal.aborted) return null;        // now() ends one whose route has changed
  mine.busy = "";
  return out;
}
export async function change() {
  if (!now() || a.busy || !ready()) return;
  a.listed = !a.listed;
  if (!a.listed || a.others) return host.render();
  const r = W.now(), body = { ...asked(), current: { ...a.at, leg: a.i - 1 } };
  const done = await run("change", async signal => {
    // Those still proposed count too, when the charge doesn't last with the ones there are
    const p = await S.planned(signal);
    if (p?.trouble) throw new Error(p.trouble);
    return told("chargeswap", { ...body, wish: S.wished(r), stops: S.fresh(p).map(s => ({ lat: s.lat, lng: s.lng, by: s.by })), seconds: p?.found.seconds ?? W.seconds(r.routes[r.index]) }, signal);
  });
  if (!done) return;
  if (done.why) { a.listed = false; host.toast(done.why, true); } else a.others = done.got.others;
  host.render();
}
export async function pick(n) {
  const row = now()?.others?.[n];
  if (!row || a.busy) return;
  const done = await run("pick", signal => told("chargeplan", { ...asked(), wish: row.wish }, signal));
  if (!done) return;
  const d = done.got, one = d && !d.trouble && !d.dropped && d.stops.find(s => !s.old && same(s, row));
  if (!one) { host.toast(done.why || d.trouble || `${row.name} doesn't get you there. The stop is as before`, true); return host.render(); }
  const { trip, places: before } = W.now(), was = before[a.i], i = a.i, places = without();
  a = opened(one, one.place);
  const undone = S.lay(d, one, undefined, places);
  const back = host.undo(trip, before, () => { W.dropNear(row, one.place, before); W.add(was); });
  host.toast(`${was.name} changed to ${row.name}`, false, { ...back, run: () => {
    const its = !!now() && same(a.at, row);
    back.run();
    undone();
    if (its && W.now()) { a = opened(was, i); host.render(); }        // its card is the former one's again
  } });
  host.show(row);
}

// MARK: On the map

// As mapsnear.js lends them to the map; null when none is open
export function marks() {
  if (!now()) return null;
  const s = stop(), one = { ...s, state: s.state || "unknown" };
  return { at: s, services: null, service: null, chargers: S.chargers([one, ...(a.listed && a.others || []).filter(o => !same(o, one))]), charger: mark(one) };
}
// One of them tapped; → whether it was one
export function tapped(said) {
  if (!said.charger || !now()) return false;
  const n = a.listed && a.others ? a.others.findIndex(o => same(o, said.charger)) : -1;
  if (n >= 0) pick(n);
  return n >= 0 || same(a.at, said.charger);
}
