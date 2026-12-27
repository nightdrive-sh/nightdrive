// A stop suggested on the open route of the Maps view (#6115), as in the window (#6062: SuggestStops.qml; ChargePlan.qml, ChargeStops.qml and
// ChargeSwap.qml for where to charge): Charge, Food and Cafe under the route give one good place at once. Nothing goes on the route before Accept. A place
// beside a charger the car stops at goes along with that stop (`near`). When the charge doesn't last the way, Charge is the plan's stops, one at a time.
// The computer finds them, with Maps' own code (mapswayask.js, lib/mapssuggest.py); here is only what is open and what is done with it.
// Unlike in the window, the plan is made when a button is pressed: each asks the public route service for several ways.
import { data } from "./mapsdata.js";
import { lang } from "./mapsfind.js";
import { glyphText } from "./glyph.js";
import { mark } from "./mapschargers.js";
import { AWAY, told } from "./mapswayask.js";
import * as W from "./mapsway.js";

// A server started before these were there hasn't got them: the route is then as it was, without the buttons
const Rules = await import("./shared/Suggest.js").catch(() => null);
let table = [];                  // suggest.json: [{ id, label, glyph, one, many, modes … }]
export async function load() {
  if (Rules && !table.length) try { const r = await fetch("/maps/suggest.json"); if (r.ok) table = await r.json(); } catch { /* as above */ }
}
export const kinds = () => table.filter(k => !k.modes || k.modes.includes(W.now()?.mode));

const none = () => ({ around: "", kind: null, place: null, others: [], stops: null, plan: null, raise: false, listed: false, busy: "", trouble: "", end: null });
// What is open: kind (suggest.json's), place and others (suggest.py's rows), stops: where to charge, of which place is one (chargeplan.py's), or null, plan: what it goes by, raise: that needs no stop more, only
// more charge at those there are, listed: Change shows,
// busy: what is being asked for (find, earlier, later, change, pick), trouble: why there is none, or what isn't known. around: the route it is for
const FRESH_MS = 60000;          // a plan is made again after this: it tells which chargers are free now
let a = none(), plan = null, wish = null;        // plan: { key: what it was asked by, when, found }; wish: below
let host = { render() {}, toast() {}, undo() {}, show() {}, said() {} };        // said: drawn, and the words under the buttons in sight
export function begin(given) { host = given; }
export function close() { a.end?.abort(); a = none(); }

const same = (p, q) => W.Stops.same(p, q);
const wayKey = r => JSON.stringify([W.held()?.hold || null, r.mode]);
const placesKey = r => JSON.stringify([r.places.map(p => [p.lat, p.lng, p.charge?.to]), r.start, r.winter]);
// "" while the route is being found, too: there is no way then to go by
export const around = () => { const r = W.now(); return r && W.whole() && r.routes.length ? `${r.trip} ${r.index} ${wayKey(r)} ${placesKey(r)}` : ""; };
// What is open, while it is for the route as it is now: another one has no use of it
export function now() { if (a.around && a.around !== around()) close(); return a; }

// MARK: What is asked

export const given = places => places.map(p => ({ lat: p.lat, lng: p.lng, ...(p.charge && { to: p.charge.to }) }));
export const route = r => ({ places: given(r.places), way: r.index, hold: W.held()?.hold || null, mode: r.mode, car: W.car(),
  now: r.places.some(p => p.now) });

// What the user has said of where to charge: { want, not, only, most } as chargeplan.py's, and the route it is of. With other places what was picked still
// holds, but not that there would be no others beside it; with another way, or another route, none of it (ChargePlan.qml)
export function wished(r) {
  if (!wish || wish.trip !== r.trip || wish.way !== wayKey(r)) wish = null;
  else if (wish.places !== placesKey(r)) wish = wish.says.want?.length ? wishOf(r, { want: wish.says.want, not: wish.says.not }) : null;
  return wish?.says || null;
}
const wishOf = (r, says) => says && { trip: r.trip, way: wayKey(r), places: placesKey(r), says };

// Where to charge, when the charge doesn't last: { found, trouble }, or null when it does. `picked`: what the wish wants is told when it can't be done
export async function planned(signal, picked = false) {
  const r = W.now(), c = W.charge();
  if (!c || W.lasts(c)) return null;
  const body = { ...route(r), wish: wished(r) }, key = JSON.stringify(body);
  if (plan?.key === key && Date.now() - plan.when < FRESH_MS) return plan;
  const d = await told("chargeplan", body, signal);
  if (d.dropped && !picked) { wish = null; return planned(signal, true); }
  if (d.dropped || d.trouble) return { found: null, trouble: d.trouble };
  return plan = { key, when: Date.now(), found: d, trouble: "" };
}
export const fresh = p => p?.found ? p.found.stops.filter(s => !s.old) : [];

// One thing at a time: what comes, { got } or { why }, or null when it is no use any more
async function run(busy, work) {
  const mine = a, end = new AbortController();
  mine.end?.abort();
  Object.assign(mine, { busy, end, trouble: "" });
  host.render();
  let out;
  try { out = { got: await work(end.signal) }; } catch (e) { out = { why: e.message }; }
  if (end.signal.aborted || now() !== mine) return null;
  mine.busy = "";
  return out;
}
async function ask(signal, more) {
  const r = W.now(), p = await planned(signal), c = W.charge();
  const charges = c ? Rules.charges(p?.found?.stops || null, r.places, r.routes[r.index].parts, c.there) : [];
  a.plan = p?.found || null;
  return told("suggest", { ...route(r), kind: a.kind.id, charges, lang, plug: r.car ? "" : data.settings?.plug || "", ...more }, signal);
}
const row = ({ place, others, trouble }) => ({ place, others, trouble });        // of an answer: its kind is only the word asked with
function show(given) {
  Object.assign(a, { listed: false }, given);
  host.render();
  host.show(a.place);
}

// MARK: What a tap does

export async function press(id) {
  const again = now().kind?.id === id && a.busy, r = W.now();
  close();
  if (again || !r?.routes.length) return host.render();
  Object.assign(a, { around: around(), kind: kinds().find(k => k.id === id) });
  // The one the device found: the computer's own may be another
  if (r.by !== "computer") { Object.assign(a, { trouble: `${AWAY} Once it does, ask for the route again.`, kind: null }); return host.render(); }
  const done = await run("find", async signal => {
    const p = id === "charge" ? await planned(signal) : null;
    if (p?.trouble) throw new Error(p.trouble);
    return fresh(p).length ? { plan: p.found, stops: fresh(p) } : p?.found.stops.length ? { plan: p.found, raise: true } : ask(signal);
  });
  if (!done) return;
  const { got, why } = done;
  if (got?.stops) return show({ ...got, place: got.stops[0], others: [] });
  if (got?.raise) { Object.assign(a, got); return host.said(); }
  if (got?.place) return show(row(got));
  Object.assign(a, { trouble: why || got.trouble, kind: null });
  host.said();
}
// Earlier (-1) or later (1) on the way than the open one; of the stops to charge at, the one before or after it
export const beyond = d => !a.stops || !!a.stops[a.stops.indexOf(a.place) + d];
export async function shift(d) {
  if (!now().place || a.busy || !beyond(d)) return;
  if (a.stops) return show({ place: a.stops[a.stops.indexOf(a.place) + d], others: [] });
  const r = W.now(), done = await run(d < 0 ? "earlier" : "later", signal => ask(signal, Rules.shifted(a.place, r.routes[r.index].seconds, d)));
  if (!done) return;
  if (done.got?.place) return show(row(done.got));
  host.toast(done.why || done.got.trouble, true);          // the open one stays
  host.render();
}
export async function change() {
  if (!now().place || a.busy) return;
  a.listed = !a.listed;
  if (!a.listed || !a.stops || a.others.length) return host.render();
  // The other chargers there are for this one, the rest of the plan with it
  const { place, stops } = a, r = W.now();
  const done = await run("change", signal => told("chargeswap", { ...route(r), wish: wished(r), current: { lat: place.lat, lng: place.lng, at: place.by.at },
    stops: stops.map(s => ({ lat: s.lat, lng: s.lng, by: s.by })), seconds: a.plan.seconds }, signal));
  if (!done) return;
  if (done.why) { a.listed = false; host.toast(done.why, true); } else a.others = done.got.others;
  host.render();
}
// One of the others in the open one's place. It was told as thought: what it really adds is asked now
export function pick(i) { const o = now().others[i]; if (o) return a.stops ? swap(o) : take(o); }
async function take(row) {
  if (a.busy && a.busy !== "pick") return;
  show({ place: row, others: [a.place, ...a.others.filter(o => o !== row)] });
  if (!row.rough) return;
  const done = await run("pick", signal => ask(signal, { want: row }));
  if (!done) return;
  if (done.got?.place) a.place = done.got.place;
  else if (done.got) { host.toast(`No road leads to ${row.name}`, true); close(); }
  host.render();
}
async function swap(row) {
  if (a.busy) return;
  const { place, others, stops } = a, r = W.now(), before = wish;
  const asked = wish = wishOf(r, row.wish);
  show({ place: row, stops: stops.map(s => s === place ? row : s), others: [] });
  const done = await run("pick", signal => planned(signal, true));
  // Closed before it was known to do: what was picked before holds
  if (!done) { if (wish === asked) wish = before; return; }
  const mine = fresh(done.got), at = mine.find(s => same(s, row));
  if (at) return show({ plan: done.got.found, stops: mine, place: at });
  wish = before;
  host.toast(done.why || done.got?.trouble || `${row.name} doesn't get you there. The stops are as before`, true);
  show({ place, others, stops });
}

export function accept() {
  const p = now().place, r = W.now();
  if (!p || a.busy) return;
  if (a.stops) return put(p);
  if (p.charge) return along(p);
  if (W.full()) return host.toast(`A route can have up to ${W.MOST} stops`, true);
  const { trip, places: before } = r, i = p.leg + 1;
  const stop = { ...Rules.bare(p), ...(p.had !== undefined && { planned: true, charge: { to: p.to, kw: p.kw, lat: p.lat, lng: p.lng } }) };
  close();
  W.order([...before.slice(0, i), stop, ...before.slice(i)]);
  host.toast(`${p.name} added as stop ${W.Stops.letter(i)}`, false, host.undo(trip, before, () => W.dropNear(stop, i, before)));
}
// With the charging stop it is beside: proposed yet, that is what goes on the route
function along(p) {
  const near = { ...Rules.bare(p), glyph: a.kind.glyph, what: a.kind.one, metres: p.charge.metres }, at = p.charge, all = a.plan?.stops || [], { trip, places: before } = W.now();
  const s = all.find(o => same(o, at) && (o.old ? Rules.placeOf(all, o) === at.place : at.place === null && o.by.at === p.at));
  if (s) return put(s, near);
  close();
  if (!before[at.place]) { host.render(); return host.toast("The charging stops changed meanwhile. Try again", true); }
  const with_ = (list, i, near) => list.map((q, n) => n === i ? { ...q, near } : q);
  W.order(with_(before, at.place, near));
  host.toast(`${before[at.place].name} now has ${Rules.named(near, before[at.place])}`, false,
    host.undo(trip, before, () => W.order(with_(W.now().places, W.now().places.findIndex(q => q.near && same(q.near, near)), undefined))));
}
// The stops of a plan (chargeplan.py's) on the route through `places`: `one` of them alone, with a place beside it (near), or all. The rest stay what is
// proposed, as far as they do. → what an Undo does beside the places: what had been picked is proposed again
export function lay(found, one, near, places) {
  const all = found.stops, says = wished(W.now()), had = wish, rest = one ? all.filter(s => !s.old && s !== one) : [];
  const list = all.filter(s => !rest.includes(s)).map(s => ({ at: s.place - rest.filter(o => o.place < s.place).length, old: s.old, place: Rules.bare(s),
    charge: { to: s.leave, kw: s.kw, lat: s.lat, lng: s.lng }, near: s === one ? near : undefined }));
  W.chargeAt(list, places);
  const only = rest.map(s => ({ lat: s.lat, lng: s.lng, at: s.by.at }));
  wish = rest.length ? wishOf(W.now(), { want: (says?.want || []).filter(w => only.some(p => same(p, w))), not: says?.not || [], only, most: only.length }) : null;
  return () => { wish = had; };
}
function put(one, near) {
  const { trip, places: before } = W.now(), found = a.plan, gone = one ? [one] : found.stops.filter(s => !s.old);
  close();
  const undone = lay(found, one, near);
  const back = host.undo(trip, before, () => gone.filter(s => !s.old).reverse().forEach(s => W.dropNear(s, s.place, before)));
  host.toast(one ? `${one.name} added${near ? `, with ${Rules.named(near, one)}` : ""}` : gone.length ? `${gone.length} charging stops added` : "Charging updated", false, { ...back, run: () => { back.run(); undone(); } });
}
export function acceptAll() { if ((now().stops || a.raise) && !a.busy) put(null); }

// MARK: On the map

export const details = () => Rules.bare(a.place);
const markOf = p => [p.lng, p.lat, p.open === true ? "open" : "unknown", p.name, p.id];
const shown = () => [a.place, ...(a.stops || []).filter(s => s !== a.place), ...a.others];
export const power = () => now().place?.kw !== undefined;         // chargers show: whose data they are is told
// As mapsnear.js lends them to the map; null when none is open
export function marks() {
  const p = now().place;
  if (!p) return null;
  const power = p.kw !== undefined, list = shown();
  return { at: p, services: power ? null : { glyph: glyphText(a.kind.glyph), marks: list.map(markOf) }, service: power ? null : markOf(p), chargers: power ? chargers(list) : null, charger: power ? mark(p) : null };
}
// The map is told of the chargers only when the list is another one (mapsnear.js): the same one while they are the same
let last = [], key = "";
export function chargers(list) { const all = list.map(mark), k = JSON.stringify(all); if (k !== key) { key = k; last = all; } return last; }
// One of them tapped; → whether it was one
export function tapped(said) {
  if (!now().place) return false;
  const p = shown().find(o => said.service ? o.id === said.service : same(o, said.charger));
  if (!p) return false;
  if (p === a.place || a.busy) return true;
  if (a.stops?.includes(p)) show({ place: p, others: [] }); else pick(a.others.indexOf(p));
  return true;
}
