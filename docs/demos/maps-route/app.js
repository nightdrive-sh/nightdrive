// The window, its keys, and the bottom bar's choices. The address can give them too, for pictures (index.html).
"use strict";
const $ = id => document.getElementById(id), side = $("side"), win = $("window"), params = new URLSearchParams(location.search);
Object.assign(S, { view: "rows", width: "full", nav: true, notes: true, spot: null });
const WIDTHS = [["full", "Full"], ["860", "860"], ["420", "420"]];

let said; // the toast, with Undo when it can be taken back
function toast(text, undo) { const t = $("toast"); t.innerHTML = `<span>${esc(text)}</span>${undo ? '<button data-act="undo">Undo</button>' : ""}`; t.className = "on"; clearTimeout(said); said = setTimeout(() => { t.className = ""; }, 4000); }
// To the charging, wherever the sidebar has it
function showCharging() { if (S.view === "rows") S.open = "charging"; S.page = "charging"; S.cur = "stop:0"; }
function toggle(id) {
  const parent = id.split("/")[0], shut = S.open === id;
  S.open = shut ? (parent !== id ? parent : "") : id;
}
const ACTS = {
  place: i => { S.spot = S.places[i].f; if (S.cur === `place:${i}`) toast("In Maps this picks another place in its stead"); },
  way: i => { if (S.places.length < 3) S.way = +i; }, mode: m => { S.mode = m; S.way = 0; S.idea = null; S.spot = null; },
  remove: i => Trip.remove(+i), swap: () => Trip.swap(), close: () => toast("In Maps this closes the route"),
  ask: () => Trip.ask(), home: () => Trip.home(), idea: k => Trip.suggest(k), more: () => { S.more = !S.more; if (S.more) S.cur = "menu:ask"; },
  accept: () => { const s = Trip.suggested; S.idea = null; if (s) Trip.put({ name: s.name, f: s.f }); }, change: () => { S.idea.i++; }, drop: () => { S.idea = null; },
  start: d => { S.start = Math.max(5, Math.min(100, S.start + +d)); }, winter: () => { S.winter = !S.winter; }, charging: () => Trip.charging(), undo: () => Trip.back(),
  fold: toggle, spot: f => { S.spot = S.spot === +f ? null : +f; }, step: () => {}, ends: () => { S.ends = !S.ends; }, page: p => { S.page = p; }, side: w => { if (w) S.open = w === "chargers" ? "chargers" : ""; else S.nav = true; },
  view: v => { S.view = v; S.open = ""; S.page = "route"; S.ends = false; S.more = false; S.cur = ""; S.idea = null; side.scrollTop = 0; }, route: r => { Trip.open(r); S.mode = "car"; S.spot = null; side.scrollTop = 0; },
  width: w => { S.width = w; S.nav = true; }, notes: () => { S.notes = !S.notes; }, nav: () => { S.nav = !S.nav; },
};
function act(what) {
  const at = what.indexOf(":"), id = at < 0 ? what : what.slice(0, at), arg = at < 0 ? undefined : what.slice(at + 1);
  if (S.more && id !== "more") S.more = false;
  ACTS[id](arg); draw();
}

let shown = "";
function draw(byKeys) {
  const n = Trip.now(), wide = S.width === "full" ? $("stage").clientWidth - (S.notes ? 322 : 0) : +S.width;
  if (S.mode !== "car" && S.open.startsWith("charg")) S.open = "";
  win.style.width = S.width === "full" ? "" : S.width + "px"; win.style.flex = S.width === "full" ? "" : "0 1 auto";
  win.className = `${wide < 900 ? "compact" : ""} ${wide < 720 ? "one" : ""} ${S.nav ? "" : "nonav"}`; document.body.dataset.view = S.view;
  side.innerHTML = VIEWS[S.view].html(n); Land.draw(n); notes(); bar();
  const cur = S.cur && side.querySelector(`[data-row="${S.cur}"]`); if (cur) { cur.classList.add("cur"); if (byKeys) cur.scrollIntoView({ block: "nearest" }); }
  win.classList.toggle("keys", !!byKeys); win.classList.toggle("opened", shown !== S.open + S.page + S.ends); shown = S.open + S.page + S.ends; $("tip").className = "";
}
function notes() {
  const v = VIEWS[S.view]; $("notes").hidden = !S.notes;
  $("notes").innerHTML = `<h2>${v.name}</h2><p>${v.about}</p>${v.where.length ? `<h3>Where each thing went</h3><dl>${v.where.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl><h3>As now</h3><p>On a place: a click changes it, ✕ or d or a right click removes it, a drag or ⌥↑ ⌥↓ moves it (the demo has no drag, right click or picking). A suggested stop’s and a charger’s tile on the map. In a narrow window the route is a line on the map, its buttons in Add stop. Every key, but one: j k only pass over the ways, and ⏎ or 1–3 picks one, so going on to the rows under them doesn’t change the way.</p>` : ""}`;
}
function bar() {
  const part = (name, id, options, on) => `<div class="choice"><span>${name}</span>${options.map(([v, t]) => `<button class="${v === on ? "on" : ""}" data-act="${id}:${v}">${t}</button>`).join("")}</div>`;
  Desk.bottom.left.innerHTML = part("Sidebar", "view", Object.entries(VIEWS).map(([k, v]) => [k, v.name]), S.view) + part("Route", "route", Object.entries(ROUTES).map(([k, r]) => [k, r.name]), S.route) + part("Window", "width", WIDTHS, S.width);
  Desk.bottom.right.innerHTML = `<div class="choice"><button class="${S.notes ? "on" : ""}" data-act="notes">Notes</button><button data-keysheet>Keys ?</button></div>`;
}

document.addEventListener("click", e => {
  if (e.target.closest("[data-keysheet]")) return void $("keys").classList.add("on");
  if ($("keys").classList.contains("on")) return void $("keys").classList.remove("on");
  const t = e.target.closest("[data-act]"); if (!t) { if (S.more) { S.more = false; draw(); } return; }
  const row = t.closest("[data-row]"), what = t.dataset.act; act(what); if (row && row === t) { S.cur = row.dataset.row; draw(); }
});
document.addEventListener("mouseover", e => {
  const t = e.target.closest("[data-tip]"), box = $("tip"); if (!t) { box.className = ""; return; }
  box.innerHTML = `${esc(t.dataset.tip)}${t.dataset.keys ? `<kbd>${esc(t.dataset.keys)}</kbd>` : ""}`; box.className = "on";
  const r = t.getBoundingClientRect(), b = box.getBoundingClientRect(); box.style.left = Math.max(8, Math.min(innerWidth - b.width - 8, r.left)) + "px"; box.style.top = (r.bottom + b.height + 12 > innerHeight ? r.top - b.height - 8 : r.bottom + 8) + "px";
});
// j and k go through what shows. In Maps now coming to a way picks it, so going on to what is under them always left the last
// one picked; in the new ones they only pass, and ⏎ or 1–3 picks
function step(d) {
  const rows = [...side.querySelectorAll(S.more ? ".menu [data-row]" : "[data-row]")], at = rows.findIndex(r => r.dataset.row === S.cur), to = rows[at < 0 ? (d > 0 ? 0 : rows.length - 1) : Math.max(0, Math.min(rows.length - 1, at + d))];
  if (!to) return; S.cur = to.dataset.row; const [k, i] = S.cur.split(":"); if (k === "way" && S.view === "now") S.way = S.places.length < 3 ? +i : S.way; if (["stop", "charger", "traffic"].includes(k)) S.spot = +to.dataset.act.split(":")[1]; if (k === "place") S.spot = S.places[i].f;
  draw(true);
}
const onRow = kind => S.cur.startsWith(kind + ":") ? +S.cur.split(":")[1] : -1;
const chargers = () => { if (S.mode !== "car") return; if (S.view === "rows") toggle("charging/all"); else { const on = S.open === "chargers" && (S.view !== "pages" || S.page === "charging"); S.page = "charging"; S.open = on ? "" : "chargers"; } };
const KEYS = {
  j: () => step(1), ArrowDown: () => step(1), k: () => step(-1), ArrowUp: () => step(-1), m: () => ACTS.mode(MODES[(MODES.findIndex(x => x[0] === S.mode) + 1) % 3][0]), b: () => Trip.swap(),
  n: () => S.idea ? ACTS.accept() : Trip.ask(), N: () => Trip.charging(), X: () => S.idea && ACTS.change(), E: () => Trip.suggest("charge"), F: () => Trip.suggest("food"), K: () => Trip.suggest("cafe"), W: ACTS.winter, "<": () => ACTS.start(-5), ">": () => ACTS.start(5),
  e: chargers, S: () => { if (S.view === "now") S.open = ""; else if (S.view === "pages") S.page = S.page === "steps" ? "route" : "steps"; else toggle("steps"); },
  d: () => { const i = onRow("place"); if (i >= 0) Trip.remove(i); }, 1: () => ACTS.way(0), 2: () => Trip.ways.length > 1 && ACTS.way(1), 3: () => Trip.ways.length > 2 && ACTS.way(2), Tab: ACTS.nav, i: ACTS.notes,
  v: () => { const all = Object.keys(VIEWS); ACTS.view(all[(all.indexOf(S.view) + 1) % all.length]); },
  Escape: () => { if (S.more) S.more = false; else if (S.idea) S.idea = null; else if (S.open) S.open = S.open.includes("/") ? S.open.split("/")[0] : ""; else if (S.ends) S.ends = false; else if (S.page !== "route") S.page = "route"; else ACTS.close(); },
};
addEventListener("keydown", e => {
  if (["Shift", "Control", "Meta", "Alt"].includes(e.key)) return;
  const sheet = $("keys"); if (sheet.classList.contains("on") || e.key === "?") { e.preventDefault(); sheet.classList.toggle("on"); return; }
  if ((e.metaKey || e.ctrlKey) && e.key === "z") { e.preventDefault(); Trip.back(); return draw(true); }
  if (e.metaKey || e.ctrlKey) return;
  if (e.altKey) { const i = onRow("place"), d = { ArrowUp: -1, ArrowDown: 1 }[e.key]; if (i >= 0 && d) { e.preventDefault(); S.cur = `place:${Trip.move(i, d)}`; draw(true); } return; }
  if (e.key === "Enter" || e.key === "l" || e.key === "h") {
    const row = S.cur && side.querySelector(`[data-row="${S.cur}"]`); e.preventDefault(); if (!row) return;
    if (e.key === "Enter" || (S.cur.startsWith("fold:") && (e.key === "l") !== row.parentElement.classList.contains("open"))) { act(row.dataset.act); draw(true); } return;
  }
  const does = KEYS[e.key]; if (does) { e.preventDefault(); does(); if (!["j", "k", "ArrowUp", "ArrowDown"].includes(e.key)) draw(true); }
});

Land.build($("map"));
const given = id => params.get(id);
Trip.open(ROUTES[given("route")] ? given("route") : "long");
if (VIEWS[given("view")]) S.view = given("view");
if (GLYPH[given("mode")]) S.mode = given("mode");
if (given("width")) S.width = given("width");
if (given("start")) S.start = +given("start");
if (given("winter") === "off") S.winter = false;
if (given("notes") === "off") S.notes = false;
if (given("nav") === "off") S.nav = false;
if (given("page")) S.page = given("page");
if (params.has("added")) { Trip.charging(); $("toast").className = ""; }
["open", "cur"].forEach(k => { if (given(k)) S[k] = given(k); });
if (S.cur.startsWith("way:")) S.way = +S.cur.slice(4);
["more", "ends"].forEach(k => { if (params.has(k)) S[k] = true; });
if (IDEAS[given("idea")]) S.idea = { kind: given("idea"), i: 0 };
draw(params.has("cur")); addEventListener("resize", () => draw());
