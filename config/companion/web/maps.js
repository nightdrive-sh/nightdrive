// Nightdrive Maps on the page (#6020, protocol.md › Maps): the desktop's map (mapsmap.js) over the whole screen in the apps' frame
// (appframe.js). The sidebar has Home, Work and Favourites, then Recents, as the window's; over the map the search at its foot
// and the place picked, a sheet from the bottom on a phone and a card at the left where there is room.
// A route of one's own is over both (mapsway.js, mapswayview.js).
// The map, the search and the details come from the map services themselves, so all of it works with the computer off
// (mapsnet.js), and so do the user's own places, from the kept list (mapsdata.js).
import { esc, toast } from "./api.js";
import { backButton, frame, frameHtml, setHead } from "./appframe.js";
import { copyText } from "./copy.js";
import { searchHtml, wireSearch } from "./floatsearch.js";
import { glyph } from "./glyph.js";
import { rewrite } from "./keepplace.js";
import { onViewport } from "./keyboard.js";
import { pullDown } from "./sheetdrag.js";
import { edgeSwipe } from "./swipe.js";
import { linkTrouble } from "./viewhead.js";
import { enter, leave } from "./viewslide.js";
import { addressOf, cardHtml } from "./mapscard.js";
import { bare, data, forget, giveAddress, load, named, onMaps, own, remember, same, savedAs, takeAddress } from "./mapsdata.js";
import { choose } from "./mapsdirections.js";
import { openEdit } from "./mapsedit.js";
import * as find from "./mapsfind.js";
import * as H from "./mapshere.js";
import * as M from "./mapsmap.js";
import { factsHtml, isOne, need } from "./mapscharging.js";
import * as credit from "./mapscredit.js";
import * as R from "./mapsroutes.js";
import * as near from "./mapsnear.js";
import * as T from "./mapstraffic.js";
import * as V from "./mapswayview.js";
import * as kinds from "./mapskinds.js";

const TYPING_MS = 300;         // a pause in the typing before the service is asked, a little over the desktop's
const NARROW_PX = 1000;        // the frame narrower than this: the sidebar a drawer
const WIDE_PX = 700;           // the map this wide has its search and card at the left, over it
const CARD_PX = 380;
const TIGHT_PX = 260;          // what shows of the screen lower than this: a phone on its side with its keyboard up
const LOW_PX = 240, BESIDE_PX = 560;    // lower than this (a phone on its side, its keyboard up) and at least so wide: what is found is beside the field
const STREET = 16, AROUND = 13;         // how close the map goes to where the device is: alone, and with services or charging points (a phone: 2 km across; the widest iPad still within a search's tiles)
const HINT = "Search for a place or address";
let closing = 0;
let view = null;               // { el, body, place, incident (one of the traffic's), busy, trouble, hours, words, found, wrong, giving ("home" or "work": its address is asked for; "way": a place of the open route's, mapswayview.js), stop, drawer, listTop }

export function openMaps(place) {
  if (view) return;
  if (closing) { clearTimeout(closing); closing = 0; M.close(); }      // opened again while the last one slides off
  history.pushState({ maps: true }, "");
  const el = document.createElement("div");
  el.className = "detail maps";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({
    title: "Maps", label: "Your places", back: backButton(),
    actions: `${H.can ? '<button class="af-tool mv-here"></button>' : ""}<button class="af-tool mv-ev" aria-label="Charging points">${glyph("ev-charger")}</button><button class="af-tool mv-jams" aria-label="Accidents and road works">${glyph("traffic-cone")}</button><button class="af-tool mv-light"></button>`,
    body: `<div class="mv-body af-float"><div class="mv-map"></div><div class="mv-edge"></div><div class="mv-say" hidden></div><div class="mv-where" role="status" hidden></div>
      <button class="pill mv-area" data-near="area" hidden></button>
      <section class="mv-list" aria-label="Nearby" hidden></section>
      <div class="mv-over">${credit.html}<div class="mv-found" hidden></div></div>${searchHtml({ placeholder: HINT, label: HINT })}
      <div class="mv-shade"></div><section class="mv-card" aria-label="Place" hidden></section></div>`,
  });
  document.body.append(el);
  enter(el);
  const body = el.querySelector(".mv-body"), card = el.querySelector(".mv-card");
  // The drawer isn't dragged out over the map, whose drags are its own: .mv-edge is only the swipe back's
  view = { el, body, place: null, words: "", found: [], drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX, list: el.querySelector(".mv-edge") }) };
  const shape = view.shape = () => {
    el.classList.toggle("tight", visualViewport.height < TIGHT_PX);
    body.classList.toggle("wide", body.clientWidth >= WIDE_PX);
    body.classList.toggle("low", body.clientHeight < LOW_PX && body.clientWidth >= BESIDE_PX);
  };
  new ResizeObserver(shape).observe(body);
  shape();
  credit.begin(body);
  const found = body.querySelector(".mv-found");
  let foundWide = 0;
  new ResizeObserver(() => { if (found.clientWidth !== foundWide) { foundWide = found.clientWidth; kinds.lay(found); } }).observe(found);
  el.addEventListener("click", click);
  edgeSwipe(el, back);
  el.addEventListener("leave", back);         // the top bar's ← (viewbar.js)
  const field = body.querySelector(".af-find input");
  // A place picked while the last letter's pause runs ends the search: its card isn't covered by the answer
  wireSearch(el, { find: text => { if (view.typed || !text && view.searching) search(text); }, delay: TYPING_MS });
  // Enter opens the first one, now or once it is found. Only this, not wireSearch's own search again over its card
  el.addEventListener("submit", e => {
    e.preventDefault();
    e.stopPropagation();
    blur();
    const words = tidy(field.value);
    const kind = !view.giving && near.named(words)[0];
    if (kind) { kinds.count(kind); return pickKind(kind); }
    if (words === view.words && view.found.length) return result(0);
    if (words !== view.words || view.answered || view.wrong || view.asked?.signal.aborted) search(words);
    view.first = true;
  }, true);
  field.addEventListener("focus", () => {
    view.searching = true;
    const words = tidy(field.value);
    if (words !== view.words || words && !view.answered) search(words); else render();       // one that was cut short
  });
  field.addEventListener("input", () => { view.first = false; view.typed = true; if (!field.value.trim()) search(""); });
  // Its head always, the rest only from its top: a long card scrolls
  const heads = [{ contains: at => !!at.closest?.(".mv-grip, .mv-top") }];
  pullDown(card, el.querySelector(".mv-shade"), { heads, log: card, close: () => { card.style.transform = ""; if (view.place || view.incident) shut(); else V.shrink(true); } });
  V.begin(wayHost);
  V.wire(card);
  const list = el.querySelector(".mv-list");
  pullDown(list, el.querySelector(".mv-shade"), { heads: [{ contains: at => !!at.closest?.(".mv-grip, .mn-head") }], log: { contains: () => false },
    close: () => { list.style.transform = ""; near.fold(true); } });
  // What stands on the sheet: the button to search the area
  new ResizeObserver(() => body.style.setProperty("--list", `${list.offsetHeight}px`)).observe(list);
  render();
  load();
  start(place);
}
const wayHost = { render: () => render(), redraw: () => { drawn.card = ""; render(); }, size: () => size(), cover: () => cover(), place: () => view.place, shut: () => { near.close(); shut(); }, incident: i => incident(i),
  details: p => pick(p, { still: true }), show: p => { view.body.querySelector(".mv-card").scrollTop = 0; M.clear(p, size(), cover()); },
  ask: words => { near.close(); askPlace("way", words); }, asked: p => { near.close(); if (view.giving === "way") giveDone(); blur(); endSearch(); set(p || null); } };
const nearHost = { render: () => render(), size: () => size(), cover: () => cover(), pick: p => pick(p, { still: true }) };
// A kind of service, or the charging points: the sheet with its list
function pickKind(kind) {
  if (!kind) return;           // kinds.json hasn't come yet
  blur();
  endSearch();
  if (view.giving) giveDone();
  view.body.querySelector(".af-find input").value = view.words = "";
  view.found = [];
  set(null);
  near.begin(kind, nearHost);
  if (near.mine() && M.map.view.zoom > AROUND) toHere(H.here());        // from the streets around the device to what is near it
  view.body.querySelector(".mv-list").scrollTop = view.listTop = 0;           // not where the kind before was scrolled
}

async function start(place) {
  const mine = view;
  try {
    const [zones] = await Promise.all([find.words(), near.load(), V.load()]);
    if (view !== mine) return;
    const kept = M.keptView(), at = kept || M.firstView(own("home"), zones), unread = !kept && !data.loaded;
    const shown = await M.show(mine.body.querySelector(".mv-map"), at, heard);
    if (!shown || view !== mine) return;
    marks = "";
    near.forget();
    V.forget();
    H.forget();
    T.begin({ render, size, trouble: words => toast(words) });
    render();
    if (place) pick(place); else if (V.on()) V.showAll(); else if (H.here()) toHere(H.here());         // found before the map was there
    else if (unread) { mine.unread = at; toHome(); }
  } catch (e) {
    console.warn("Maps:", e);
    if (view === mine) { mine.broken = "The map couldn't be loaded."; render(); }
  }
}

// A first start before the computer's list has come doesn't know Home yet (#6237): the map is taken there with the list, unless
// it has been moved or something is open on it by then
function toHome() {
  const at = view?.unread, home = own("home");
  if (!at || !data.loaded) return;
  view.unread = null;
  const still = ["lng", "lat", "zoom"].every(k => Math.abs(M.map.view[k] - at[k]) < 1e-6);
  if (home && still && !view.place && !near.on() && !V.on()) M.jump(M.firstView(home));
}

function heard(said) {
  if (!view) return;
  credit.heard(said);
  if (near.heard(said)) return;
  if (said.service || said.charger) return view.searching ? aside() : V.marked(said);
  if (said.still) T.looked();
  if (said.still && (near.on() || T.on())) render();
  if (said.way !== undefined) return V.tapped(said.way);
  if (said.traffic) return incident(T.find(said.traffic));
  if (said.broken) { view.broken = said.broken; render(); }
  if (said.mark) { const p = data.places.find(f => f.key === said.mark); if (p) pick(p, { still: true }); }
  if (said.asked) tapped(said.asked);
  if (said.error || said.tiles) say();
}

const back = () => { if (history.state?.maps) history.back(); else end(); };
onViewport(() => view?.shape());
addEventListener("popstate", () => { if (view && !history.state?.maps) end(); });
function end() {
  if (!view) return;
  const { el, stop } = view;
  stop?.abort();
  credit.end();
  near.close();
  T.close();
  V.end();
  kinds.close();
  H.clear();
  need(false);
  view = null;
  leave(el);
  closing = setTimeout(() => { closing = 0; M.close(); }, 600);       // once it has slid off with its picture
}
addEventListener("online", () => {
  if (!view) return;
  if (M.map.failed) { M.again(); marks = ""; near.forget(); V.forget(); T.forget(); H.forget(); render(); }
  near.again();
  T.again();
});

// Where the device is: the map goes there, and what is open over it makes room. Pressed again while it looks, it stops
function locate() {
  if (H.looking()) { H.clear(); return render(); }
  blur();
  endSearch();
  shut();
  H.find({ render, found: toHere });
}
const toHere = at => near.located(M.toHere(at, size(), cover(), near.on() ? AROUND : STREET));

// MARK: A place

const size = () => ({ wide: view.body.clientWidth, high: view.body.clientHeight });
function cover() {
  const over = [".mv-card", ".mv-list"].map(s => view.body.querySelector(s)), card = over.find(e => !e.hidden);
  return !card ? { left: 0, foot: 0 } : view.body.classList.contains("wide") ? { left: CARD_PX + 16, foot: 0 } : { left: 0, foot: card.offsetHeight };
}

// A place found, or one of the lists': its card, and the map goes there. still: tapped on the map, which stays
function pick(p, { still = false, kept = false } = {}) {
  if (view.giving === "way") return V.take(p);
  blur();
  endSearch();
  if (view.giving) giveDone();
  view.drawer(false);
  set(p);
  if (!kept && !p.which) remember(p);
  if (still) M.clear(p, size(), cover()); else M.toPlace(p, size(), cover());
  details(p);
}
function set(p) {
  view.stop?.abort();
  if (p && H.looking()) H.clear();           // the user went elsewhere: the map isn't taken from there
  Object.assign(view, { place: p, incident: null, trouble: "", busy: false, hours: view.body.classList.contains("wide") });
  view.body.querySelector(".mv-card").scrollTop = 0;
  render();
}
// One of the traffic's disturbances, tapped on the map: its card, in the place's stead
function incident(i) {
  if (view.searching) return aside();
  if (!i) return;
  if (view.giving) giveDone();
  set(null);
  view.incident = i;
  render();
  M.clear({ lng: i.at[0], lat: i.at[1] }, size(), cover());
}
// A saved route, found anew: the map shows the whole of it once it is
function openRoute(r) {
  if (!r) return;
  blur();
  endSearch();
  if (view.giving) giveDone();
  near.close();
  view.drawer(false);
  set(null);
  if (V.open(r)) V.showAll(); else choose({ places: r.places, mode: r.mode }, () => {});        // its link needs no server
}
// A tap on the map beside the search only puts it away, and what it asked a place for
function aside() {
  if (view.giving === "way") return V.cancel();
  blur();
  endSearch();
  render();
}
async function ask(work) {
  const mine = view, stop = mine.stop = new AbortController();
  mine.busy = true;
  render();
  let got = null;
  try { got = await work(stop.signal); }
  catch (e) { if (!stop.signal.aborted) mine.trouble = e.message; }
  if (stop.signal.aborted || view !== mine) return null;
  mine.busy = false;
  return { got };
}
// A found place under the name it was asked by: one named by its address then shows the whole address
const as = (found, name) => !name || name === found.name ? found : { ...found, name, address: found.full || found.address };

async function details(p) {
  if (!p.id) return;
  const a = await ask(s => find.lookup(p.id, s));
  if (!a) return;
  if (a.got) view.place = { ...as(a.got, p.name), key: p.key, lat: p.lat, lng: p.lng, zoom: p.zoom, box: p.box };
  else view.trouble ||= "This place is no longer in OpenStreetMap.";
  render();
}
// A tap on the map: { lng, lat, zoom }, and { id, name } where a place's own mark is under it
async function tapped(at) {
  if (view.searching) return aside();
  if (!view.giving && V.opens(at)) return;
  if ((view.place || view.incident) && !at.id) return shut();
  if (!at.id && (H.under(at) || V.under(at))) return;           // the dot itself: looked up, where the user is would go out and be kept
  if (view.giving) giveDone();
  const near = { id: at.id || "", name: at.name || `${at.lat.toFixed(5)}, ${at.lng.toFixed(5)}`, kind: "", glyph: "map-pin", lat: at.lat, lng: at.lng,
                 address: [], brief: "", cc: "", zoom: at.zoom, box: null };
  set(near);
  M.clear(near, size(), cover());
  let a = await ask(s => at.id ? find.lookup(at.id, s) : find.here(at.lat, at.lng, at.zoom, s));
  // A mark whose place is gone since, or that Nominatim leaves out: the address there, under the mark's name
  if (a && !a.got && !view.trouble) a = await ask(s => find.here(at.lat, at.lng, 18, s));
  if (!a) return;
  if (a.got) {
    view.place = { ...as(a.got, at.name), lat: at.lat, lng: at.lng, zoom: at.zoom, box: null };
    remember(view.place);
  }
  render();
}
function shut() {
  if (!view) return;
  if (view.giving) giveDone();
  set(null);
}

// MARK: The search

const blur = () => document.activeElement?.blur?.();
const tidy = text => text.trim().replace(/\s+/g, " ");
// The search is over: no pause's search nor an answer on its way opens or covers anything any more
function endSearch() {
  view.searching = view.typed = view.first = false;
  kinds.close();
  view.asked?.abort();
}
async function search(text) {
  const mine = view, words = tidy(text);
  mine.words = words;
  mine.asked?.abort();
  mine.searching = true;
  const mark = mine.asked = new AbortController();
  const saved = words && !addressing() ? named(words) : [];
  Object.assign(mine, { found: saved, wrong: "", answered: false });
  render();
  if (words.length < 2) return;
  try {
    const got = await find.search(words, M.map.view, mark.signal);
    mine.found = [...saved, ...got.filter(p => !saved.some(f => same(f, p)))];
  } catch (e) {
    if (mark.signal.aborted) return;
    mine.wrong = e.message;
  }
  if (mark.signal.aborted || view !== mine) return;
  mine.answered = true;
  if (mine.first && mine.found.length) return result(0);
  mine.first = false;
  render();
}
const addressing = () => !!view.giving && view.giving !== "way";
function result(i) {
  const p = view.found[i];
  view.first = false;
  if (!p) return;
  if (!addressing()) return pick(p);
  // Home's or Work's address, asked for from its row or its card
  const which = view.giving, there = own(which);
  const undo = giveAddress(which, p, !!there);
  giveDone();
  pick(own(which) || p);
  toast(`${which === "home" ? "Home" : "Work"} address ${there ? "changed" : "saved"}`, false, { label: "Undo", run: undo });
}
const askAddress = which => askPlace(which, `Search for your ${which} address`);
function askPlace(what, words) {
  if (view.giving === "way" && what !== "way") V.left();
  set(null);
  view.drawer(false);
  view.giving = what;
  const field = view.body.querySelector(".af-find input");
  field.value = "";
  field.placeholder = words;
  search("");
  field.focus();
}
function giveDone() {
  if (view.giving === "way") V.left();
  view.giving = "";
  const field = view.body.querySelector(".af-find input");
  field.value = "";
  field.placeholder = HINT;
  Object.assign(view, { words: "", found: [] });
}

// MARK: Drawing

const rowHtml = (p, at) => `<button class="af-item" ${at}>${glyph(p.glyph || "map-pin")}<span class="af-t"><b>${esc(p.name)}</b>${
  [p.kind, p.brief].some(Boolean) ? `<span>${esc([p.kind, p.brief].filter(Boolean).join(" · "))}</span>` : ""}</span></button>`;
const kindRow = k => `<button class="af-item" data-kind="${k.id}">${glyph(k.glyph)}<span class="af-t"><b>${esc(k.label)}</b><span>Show on the map</span></span></button>`;
function foundHtml() {
  const way = view.giving === "way", ask = way ? V.askHtml(view.words) : "";
  if (!view.words) return addressing() ? "" : (way ? ask : kinds.html(near.kinds)) + data.places.map((p, i) => rowHtml(p, `data-own="${i}"`)).join("") + recents().map(p => rowHtml(p, `data-recent="${data.recents.indexOf(p)}"`)).join("");
  const w = view.words.toLowerCase(), routes = view.giving ? "" : data.routes.map((r, i) => r.name.toLowerCase().includes(w) ? rowHtml(R.rowOf(r), `data-route="${i}"`) : "").join("");
  return ask + (view.giving ? [] : near.named(view.words)).map(kindRow).join("") + view.found.map((p, i) => rowHtml(p, `data-found="${i}"`)).join("") + routes +
    (view.wrong ? `<p class="mv-none">${esc(view.wrong)}</p>` : view.answered && !view.found.length && !routes ? '<p class="mv-none">Nothing found.</p>' : "");
}
const recents = () => data.recents.filter(r => !data.places.some(f => same(f, r)));

// A long list folds under a row that shows the rest, as in the window (FoldList.qml); the open card's place shows all the same
const MOST = { own: 10, routes: 5, late: 5 };
const unfolded = new Set();
function fold(name, rows, places) {
  const most = MOST[name], picked = places.findIndex(p => p && (p.places ? p.key === V.key() : view.place && same(p, view.place)));
  if (rows.length <= most) return rows.join("");
  const more = (label, count = "") => `<button class="af-row mv-add" data-fold="${name}">${glyph(count ? "chevron-down" : "chevron-up")}<span>${label}</span>${count && `<b>${count}</b>`}</button>`;
  if (unfolded.has(name)) return rows.join("") + more("Show fewer");
  const shown = rows.filter((r, i) => i < most || i === picked), rest = rows.length - shown.length;
  return shown.join("") + (rest ? more("More…", rest) : "");
}

function sideHtml() {
  const row = (p, at, end = "") => `<div class="mv-row"><button class="af-row${view.place && same(p, view.place) ? " on" : ""}" ${at}>${glyph(p.glyph || "map-pin")}<span>${esc(p.name)}</span></button>${end}</div>`;
  const usual = ["home", "work"].filter(w => data.loaded && !own(w)).map(w =>
    `<button class="af-row mv-add" data-give="${w}">${glyph(w === "home" ? "house" : "briefcase")}<span>Add ${w} address</span></button>`);
  // Home and Work are first there, with an address or without
  const rows = data.places.map((p, i) => [p, row(p, `data-own="${i}"`)]), of = w => rows.filter(([p]) => p.which === w);
  const first = ["home", "work"].flatMap(w => of(w).length ? of(w) : usual.filter(h => h.includes(`"${w}"`)).map(h => [null, h])), all = [...first, ...of("")];
  const late = fold("late", recents().map(p => row(p, `data-recent="${data.recents.indexOf(p)}"`,
    `<button class="mv-forget" data-forget="${data.recents.indexOf(p)}" aria-label="Remove ${esc(p.name)} from Recents">${glyph("x")}</button>`)), recents());
  const none = data.loaded ? !data.places.length && '<p class="mv-hint">No favourites yet. Save a place to see it here.</p>'
    : '<p class="mv-hint">Your favourites come from the computer, once it is on.</p>';
  const routes = fold("routes", data.routes.map((r, i) => `<div class="mv-row"><button class="af-row${r.key === V.key() ? " on" : ""}" data-route="${i}">${glyph("route")}<span>${esc(r.name)}</span></button></div>`), data.routes);
  return `<div class="af-sec">Favourites</div>${fold("own", all.map(([, h]) => h), all.map(([p]) => p))}${none || ""}
    <div class="af-sec">Routes</div>${routes}<button class="af-row mv-add" data-way="new">${glyph("plus")}<span>New route</span></button>
    <div class="af-sec">Recents</div>${late || '<p class="mv-hint">No recent places.</p>'}`;
}

// The map's own trouble, over it
function say() {
  const el = view.body.querySelector(".mv-say");
  const words = view.broken || (M.map.failed && !M.map.some ? "No connection to the map." : "");
  el.hidden = !words;
  if (el.textContent !== words) el.textContent = words;
}

let marks = "", drawn = {};
const put = (el, name, html) => { if (drawn[name] === html && el.childNodes.length) return; drawn[name] = html; rewrite(el, html); };
function render() {
  if (!view) return;
  const { el, body, place } = view, mine = savedAs(place), jam = view.incident = T.draw(view.incident), way = !place && !jam && V.on() && !near.on(), open = !!(place || jam || way);
  setHead(el, "Maps", data.waiting ? `${data.waiting} waiting for the computer` : "");
  linkTrouble(el, data.waiting ? `${data.waiting} change${data.waiting === 1 ? "" : "s"} to your places waiting for the computer` : "");
  put(el.querySelector(".af-rows"), "side", sideHtml());
  const light = el.querySelector(".mv-light");
  light.innerHTML = glyph(M.map.light ? "moon" : "sun");
  light.setAttribute("aria-label", M.map.light ? "Dark map" : "Light map");
  body.classList.toggle("light", M.map.light);
  const spot = el.querySelector(".mv-here"), where = body.querySelector(".mv-where"), words = open || view.searching ? "" : H.html();
  if (spot) {
    put(spot, "spot", H.looking() ? glyph("loader-circle", "turn") : glyph("locate-fixed"));
    spot.setAttribute("aria-label", H.looking() ? "Stop looking for my location" : "My location");
    spot.setAttribute("aria-pressed", !!H.here());
  }
  where.hidden = !words;
  put(where, "where", words);
  H.draw();
  const found = body.querySelector(".mv-found"), html = view.searching ? foundHtml() : "";
  found.hidden = !html;
  put(found, "found", html);
  kinds.lay(found);
  const card = body.querySelector(".mv-card");
  card.hidden = !open || !!view.searching;
  body.classList.toggle("carded", !card.hidden);
  if (place) put(card, "card", cardHtml(place, mine, view, factsHtml(place, view.hours), V.placeActs(place)));
  if (jam) put(card, "card", T.cardHtml(jam));
  if (way && !card.classList.contains("moving")) put(card, "card", V.html());
  card.classList.toggle("way", way);
  card.classList.toggle("folded", way && V.small());
  V.draw();
  const list = body.querySelector(".mv-list"), area = body.querySelector(".mv-area"), ev = near.kindOf() === "charging";
  const hide = !near.on() || open || !!view.searching, back = list.hidden && !hide;
  if (hide && !list.hidden) view.listTop = list.scrollTop;         // out of sight it forgets where it was scrolled
  list.hidden = hide;
  body.classList.toggle("listed", !list.hidden);
  list.classList.toggle("folded", near.folded());
  if (!list.hidden) put(list, "list", near.html());
  if (back) list.scrollTop = view.listTop || 0;
  const again = list.hidden ? "" : near.areaHtml();
  area.hidden = !again;
  put(area, "area", again);
  el.querySelector(".mv-ev").setAttribute("aria-pressed", ev);
  el.querySelector(".mv-jams").setAttribute("aria-pressed", T.on());
  credit.draw({ ev: ev || way && V.powers(), way: V.drawn(), traffic: T.creditHtml() });
  need(ev || isOne(place) || way && V.charger(), render);
  say();
  // The map's: a mark for each, the picked one's lit, and a pin where there is none
  const marked = near.draw(place), shown = marked && mine ? data.places.filter(p => p !== mine) : data.places;       // one mark for a saved charging point
  const now = JSON.stringify(shown.map(p => [p.key, p.name, p.glyph, p.lng, p.lat]));
  if (now !== marks) { marks = now; M.marks(shown); }
  M.picked(mine?.key || "");
  M.pin(place && !mine && !marked ? place : null);
}
onMaps(() => { render(); toHome(); });

function click(e) {
  if (!view) return;
  const at = name => e.target.closest(`[data-${name}]`)?.dataset[name];
  if (e.target.closest(".af-head [data-back]")) return back();
  if (e.target.closest(".mv-light")) { M.setLight(!M.map.light); return render(); }
  if (e.target.closest(".mv-here")) return locate();
  if (e.target.closest(".mv-jams")) return T.toggle();
  if (at("here")) return H.click(at("here"));
  if (e.target.closest(".mv-ev")) {
    if (near.kindOf() !== "charging") return pickKind(near.kinds.find(k => k.id === "charging"));
    near.close();
    return render();
  }
  if (at("kinds")) { kinds.toggle(); return render(); }
  if (at("kind")) {
    const kind = near.kinds.find(k => k.id === at("kind"));
    kinds.count(kind);
    return pickKind(kind);
  }
  if (near.on() && near.click(e.target)) return;
  if (at("fold")) {
    if (!unfolded.delete(at("fold"))) unfolded.add(at("fold"));
    return render();
  }
  if (at("forget")) {
    const p = data.recents[at("forget")], undo = forget(p);
    return toast(`${p.name} removed from Recents`, false, { label: "Undo", run: undo });
  }
  if (V.click(e.target)) return;
  if (at("own")) return pick(data.places[at("own")]);
  if (at("recent")) return pick(data.recents[at("recent")], { kept: true });
  if (at("found")) return result(+at("found"));
  if (at("route")) return openRoute(data.routes[at("route")]);
  if (at("give")) return askAddress(at("give"));
  const p = view.place, what = at("do");
  if (what === "close") return shut();
  if (what === "directions") return choose(V.link(), () => { drawn.card = ""; render(); });
  if (!p || !what) return;
  const mine = savedAs(p);
  if (what === "hours") { view.hours = !view.hours; render(); }
  if (what === "copy") copyText(addressOf(p)).then(ok => toast(ok ? "Address copied" : "Couldn't copy", !ok));
  if (what === "edit") openEdit(mine?.saved ? mine : bare(p));
  if (what === "address") askAddress(mine.which);
  if (what === "noaddress") {
    const undo = takeAddress(mine.which);
    shut();
    toast(`${mine.name} address removed`, false, { label: "Undo", run: undo });
  }
}
