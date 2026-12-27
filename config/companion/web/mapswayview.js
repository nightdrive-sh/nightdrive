// What the Maps view does with its open route (#6114): the taps on its card (mapswaycard.js), a place asked for with the view's search, and its
// line and letters on the map. The words and the Undos are the desktop's (RouteHands.qml). The route itself is mapsway.js's.
import { esc, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { directionsHtml } from "./mapsdirections.js";
import { here as addressAt } from "./mapsfind.js";
import * as H from "./mapshere.js";
import * as M from "./mapsmap.js";
import * as R from "./mapsroutes.js";
import * as near from "./mapsnear.js";
import * as S from "./mapssuggest.js";
import { ideaHtml } from "./mapssuggestcard.js";
import * as Stop from "./mapsstop.js";
import { stopHtml } from "./mapsstopcard.js";
import * as T from "./mapstraffic.js";
import * as W from "./mapsway.js";
import { cardHtml, placeActs as acts } from "./mapswaycard.js";
import { moveRows } from "./podcastmove.js";
import * as G from "./shared/MapMath.js";

const LEAST = "A route needs a start and a destination", ROUGH = "Your location is known only roughly, so a route can't start or end there";
const LETTER_PX = 20;            // from a letter's middle, a finger's
const PILL_PX = 33;              // how far over a charger's pill the letter is, as in the window (shell.qml)
const TOP_PX = 24, FOOT_PX = 40;        // the end's mark, which stands over its point, and the © button under the line
// The view's: { render, redraw (the card anew), size, cover, place (the card's), ask(words): its search asks for a place, asked(p): it no longer does,
// and p goes on the card, shut: the place's card away, incident(i) }
let host = null;
let want = null;                 // the place being picked: { i: which of the route's, add: a new one before it, words }, or null
let origin = null;               // whose card the route was begun from: there again when no start is given
let fold = "", folded = false;        // which of the card's folds is open; the card down to its head

export function begin(given) {
  host = given;
  const its = { render: () => host?.render(), toast: (...given) => host && toast(...given), undo, show: p => host?.show(p) };
  Stop.begin(its);
  S.begin({ ...its, said: () => { host?.render(); document.querySelector(".ms-kinds + p")?.scrollIntoView({ block: "nearest" }); } });
  W.begin({ render: () => host?.render(), found: () => { if (!host) return; host.render(); showAll(); }, say: words => host && toast(words) });
}
export const load = () => S.load();
export const powers = () => S.power() || charger();
// A charger of the route's is open: how it is now is told
export const charger = () => !S.now().place && !!Stop.now();
// The view closes. A route from where the device is isn't kept over that
export function end() {
  if (want) { want = null; if (!W.whole()) W.close(); }
  if (W.now()?.places.some(p => p?.now)) W.close();
  S.close();
  Stop.close();
  host = null;
}
export const on = () => !!W.now();
export const key = () => W.now()?.key || "";
export const asking = () => !!want;
export const small = () => folded && !S.now().place && !Stop.now();
// Pulled down, a suggested stop or a charger goes, and the route's card folds
export function shrink(yes) { if (S.now().place) S.close(); else if (Stop.now()) Stop.close(); else folded = yes; host.render(); }
export const html = () => S.now().place ? ideaHtml() : Stop.now() ? stopHtml() : cardHtml(fold);
// One of the suggested stops, or of the chargers there are for one, tapped on the map
export function marked(said) { if (S.tapped(said) || Stop.tapped(said)) host.shut(); }
const lifted = p => letters.find(m => W.Stops.same(m, p))?.beside || 0;
// The letter of a charging stop tapped, where it is drawn (over its pill, while that shows): its card; → whether it was one
export function opens(at) {
  const px = q => G.offset(M.map.view, q.lng, q.lat), a = px(at);
  const i = want || S.now().place ? -1 : (W.now()?.places || []).findIndex((p, n) => { if (!Stop.is(n)) return false; const b = px(p); return Math.hypot(a.x - b.x, a.y - (b.y - lifted(p))) < LETTER_PX; });
  if (i < 0) return false;
  host.shut();
  Stop.open(i);
  return true;
}
export const link = () => { const r = W.now(); return { places: r.places, mode: r.mode }; };
export const placeActs = p => W.ready ? acts(p) : directionsHtml(p);

const usable = () => { if (!W.ready) toast("Routes start working once Companion is restarted on the computer", true); return W.ready; };
function fresh() { fold = ""; folded = false; }
// The open route goes: one that is nowhere else can be had back, in whatever came in its place
function leave() {
  const r = W.now(), loses = W.whole() && (!W.doc() || W.altered());
  W.close();
  if (loses) toast("Route closed", false, { label: "Undo", run: () => { if (host) { left(); host.asked(); W.resume(r); } } });
}
// A point tapped whose address hadn't come yet, by its coordinates until it does
function name(p) {
  if (!p.id && !p.kind && /^-?\d+\.\d{5}, -?\d+\.\d{5}$/.test(p.name)) addressAt(p.lat, p.lng, 18).then(a => { if (a?.name) { W.rename(p, a.name); host?.render(); } }, () => {});
}
// A route to p, or without one, to a place asked for
export function to(p) {
  if (!usable()) return;
  fresh();
  origin = p;
  if (!p) leave();
  W.to(p);
  next();
  if (p) name(p);
}
// → whether it did: not on a server without what a route needs
export function open(d) {
  if (!usable()) return false;
  leave();
  fresh();
  W.open(d);
  return true;
}

// MARK: A place asked for

function next() {
  const i = W.missing();
  if (i >= 0) return pickAt(i);
  want = null;
  host.asked();
}
function pickAt(i, add = false) {
  const last = W.now().places.length - 1;
  want = { i, add, words: add ? "Add a stop" : i === 0 ? "Choose a start" : i === last ? "Choose a destination" : `Choose stop ${W.Stops.letter(i)}` };
  host.ask(want.words);
}
export function take(p) {
  const { i, add } = want, why = W.unfit(p, i, add);
  if (why) return toast(why, true);
  W.put(p, i, add);
  next();
  name(p);
}
// Left without one: the route stays as it was, and without both its ends there is none
export function left() {
  if (!want) return;
  want = null;
  if (!W.whole()) W.close();
}
export function cancel() {
  const lone = W.whole() ? null : origin;
  left();
  host.asked(lone);
}
// Whether a tap on the map is where the device was as the route was begun: as the dot's own, it is looked up nowhere
export const under = at => !!W.now()?.places.some(p => p?.now && H.near(at, p));
async function takeHere() {
  const mine = want;
  await H.find({ render: () => host?.render(), failed: words => toast(words, true), found: at => {
    if (!mine || want !== mine) return;
    if (at.rough) return toast(ROUGH, true);
    take({ id: "", now: true, name: "My location", kind: "", glyph: "locate-fixed", lat: at.lat, lng: at.lng });
  } });
}
// Over the search's places while one is asked for
export function askHtml(words) {
  const row = (way, icon, name) => `<button class="af-item" data-way="${way}">${icon}<span class="af-t"><b>${name}</b></span></button>`;
  return `<div class="mw-ask"><b>${esc(want.words)}</b><button class="af-tool" data-way="cancel" aria-label="Cancel">${glyph("x")}</button></div>` + (words ? ""
    : (H.can && !want.add ? row("here", H.looking() ? glyph("loader-circle", "turn") : glyph("locate-fixed"), "My location") : "") + (want.add && W.returnable() ? row("return", glyph("undo-2"), "Return to start") : ""));
}

// MARK: On the map

let ways = [], index = -1, ends = "", letters = [];
export function draw() {
  const r = W.now(), o = r && W.others(), all = !r ? [] : r.routes.concat(o?.shown ? o.list.map(x => x.way) : []);
  const lent = S.marks() || Stop.marks(), pills = lent?.chargers || [];
  near.lend(lent);
  T.lend(r?.traffic ? { ...r.traffic, items: W.jams()?.items || [] } : null);
  if (all.length !== ways.length || all.some((w, i) => w !== ways[i]) || r && r.index !== index) {
    [ways, index] = [all, r ? r.index : -1];
    M.layer("route", all.length ? { lines: all.map(w => w.line), index } : null);
  }
  const marks = r ? W.Stops.marks(r.places).map(m => ({ lat: m.place.lat, lng: m.place.lng, letter: m.letter, end: m.end,
    ...(pills.some(([lng, lat]) => W.Stops.same({ lng, lat }, Stop.spot(m.place))) && { beside: PILL_PX }) })) : [], now = JSON.stringify(marks);
  if (now === ends || !ends && !marks.length) return;
  ends = now;
  letters = marks;
  M.layer("ends", marks.length ? marks : null);
}
export const drawn = () => ways.length > 0;
export function forget() { ways = []; index = -1; ends = ""; }         // the map was made anew
// The whole of it in sight
export function showAll() {
  const r = W.now(), way = r?.routes[r.index], list = r?.places.filter(Boolean) || [];
  if (!list.length) return;
  const over = host.cover(), beside = over.left > 0, room = { left: over.left, foot: over.foot + FOOT_PX, top: beside ? 0 : TOP_PX };
  const x = list.map(p => p.lng), y = list.map(p => p.lat), b = way?.box || [Infinity, Infinity, -Infinity, -Infinity];
  M.toBox([Math.min(b[0], ...x), Math.min(b[1], ...y), Math.max(b[2], ...x), Math.max(b[3], ...y)], host.size(), room, list.find(p => p.now));
}
// Another way tapped on the map: the route's own, then those beside a route with stops
export function tapped(i) {
  const many = W.now()?.routes.length || 0;
  if (i < many) { W.choose(i); showAll(); } else other(i - many);
}

// MARK: The taps

// An Undo of what was just done to the places: as they were before it, or on a route changed meanwhile, `otherwise`. pick: the way picked then
function undo(trip, before, otherwise, pick) {
  const after = W.now().places;
  return { label: "Undo", run: () => {
    if (host && want && W.whole()) cancel();         // a place asked for since
    const r = W.now();
    if (!host || !r || r.trip !== trip || want) return;
    if (pick !== undefined) r.pick = pick;
    if (r.places.length === after.length && r.places.every((p, i) => W.Stops.same(p, after[i]))) W.order(before); else otherwise();
  } };
}
function add(p) {
  if (!W.fits(p)) return toast(W.full() ? `A route can have up to ${W.MOST} stops` : "That place is already on the route", true);
  const { trip, places } = W.now(), i = W.add(p);
  host.shut();
  name(p);
  toast(`Added as stop ${W.Stops.letter(i)}`, false, undo(trip, places, () => { const n = W.now().places.findIndex(o => W.Stops.same(o, p)); if (n >= 0) W.drop(n); }));
}
function drop(i) {
  const { trip, places } = W.now(), p = places[i];
  if (!W.drop(i)) return toast(places.length > 2 ? `Only ${places[0].name} would be left on the route` : LEAST, true);
  toast(`${p.name} removed from the route`, false, undo(trip, places, () => { if (W.fits(p)) W.add(p); }));
}
function other(i) {
  const r = W.now(), { trip, places, pick } = r, charges = places.some(p => p.charge);
  W.takeOther(i);
  toast(charges ? "Way changed. Its charging stops were for the other way" : "Way changed", false, undo(trip, places, () => W.ask(), pick));
}
function save() {
  const r = W.now(), given = W.kept(), d = W.doc();
  if (!given) return toast("A route from My location can't be saved. Choose another place there", true);
  R.openSave({ d, altered: W.altered(), given: { ...given, ...W.facts() }, title: W.title(),
    note: r.by === "device" && r.index ? ". The way you picked couldn't be kept, as your computer didn't find it" : "", then: key => { r.key = key; host?.render(); } });
}
function close() {
  leave();
  want = null;
  host.render();
}
const does = {
  to: () => to(host.place()), stop: () => add(host.place()), new: () => to(null), place: i => pickAt(i), charger: i => { S.close(); Stop.open(i); }, drop: i => { Stop.close(); drop(i); }, close, save, cancel, here: takeHere,
  add: () => W.full() ? toast(`A route can have up to ${W.MOST} stops`, true) : pickAt(W.now().places.length - 1, true),
  return: () => { const { trip, places } = W.now(); W.goBack(); next(); toast(`Returns to ${places[0].name}`, false, undo(trip, places, () => {})); },
  reverse: () => W.reverse(), again: () => W.ask(), head: () => shrink(!folded),
  pick: i => { W.choose(i); showAll(); }, other, jam: i => host.incident(W.jams().items[i]),
};
const idea = { close: () => { S.close(); host.render(); }, accept: S.accept, all: S.acceptAll, change: S.change, pick: S.pick, earlier: () => S.shift(-1), later: () => S.shift(1),
  details: () => host.details(S.details()) };
const its = { close: () => { Stop.close(); host.render(); }, change: Stop.change, pick: Stop.pick, details: () => host.details(Stop.details()) };
// → whether the tap was the route's
export function click(target) {
  const own = target.closest("[data-idea]")?.dataset;
  if (own) { if (own.idea === "kind") S.press(own.id); else (charger() ? its : idea)[own.idea]?.(own.i === undefined ? undefined : +own.i); return true; }
  const el = target.closest("[data-way]");
  if (!el) return false;
  const { way, i, mode, id } = el.dataset;
  if (way === "mode") W.go(mode);
  else if (way === "fold" && id === "ways") W.turnOthers();
  else if (way === "fold") { fold = fold === id ? "" : id; host.render(); }
  else does[way]?.(i === undefined ? undefined : +i);
  return true;
}
// The card's rows dragged by their grips
export function wire(card) {
  // The grip's touch isn't a pull of the sheet (sheetdrag.js, which listens for it on the card too)
  card.addEventListener("touchstart", e => { if (e.target.closest(".mw-grip")) e.stopPropagation(); }, { capture: true, passive: true });
  moveRows(card, (from, place) => { if (!W.move(+from, place - 1)) toast(W.TWICE, true); host.redraw(); }, () => host.redraw(),
           { grip: ".mw-grip", row: ".mw-place", list: ".mv-card", id: "at" });
}
