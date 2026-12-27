// The window around the ways (views.js), the clock that copies, and the bottom bar's choices.
"use strict";
const $ = id => document.getElementById(id), params = new URLSearchParams(location.search);
const S = { view: "side", copies: 2, width: "full", long: false, notes: true, open: null, tick: 0, list: [] };
const names = () => S.long ? LONG : SHORT;
function start() { S.list = COPIES().slice(0, S.copies); S.open = null; said = ""; files(); }
function files() { S.list.forEach(c => { c.file = names()[(c.n + S.tick) % names().length]; }); }
let said = "", gone = 0;
function tell(text) { said = `<span>${text}</span><button class="stop" data-act="undo">Undo</button>`; clearTimeout(gone); gone = setTimeout(() => { said = ""; draw(); }, 7000); }
function over(c, stopped) {
  S.list = S.list.filter(x => x !== c); if (S.open === c.id || !S.list.length) S.open = null;
  const n = stopped ? Math.round(c.count * c.done / c.total) : c.count; if (c.net && !S.list.some(x => x.up)) S.list.push(UPLOAD(c));
  tell(`${stopped ? "Stopped: " : ""}${c.past} ${n} items`);
}
const ACTS = {
  view: v => { S.view = v; S.open = null; }, copies: n => { S.copies = +n; start(); }, width: w => { S.width = w; S.open = null; }, long: v => { S.long = v === "1"; files(); }, notes: () => { S.notes = !S.notes; },
  open: i => { S.open = S.open === +i ? null : +i; }, list: () => { S.open = S.open === null ? 0 : null; }, stop: i => over(S.list.find(c => c.id === +i), true), undo: () => { said = ""; },
  finish: () => { const c = S.list[0]; if (c) c.done = c.total * 0.985; }, again: start,
};

const VOID = () => "";
function draw() {
  const v = VIEWS[S.view], cs = S.list, w = S.width === "full" ? $("stage").clientWidth - (S.notes ? 302 : 0) : +S.width, narrow = w < 640;
  const win = $("window"); win.style.flex = S.width === "full" ? "" : `0 0 ${w}px`; win.className = narrow ? "narrow" : w < 800 ? "mid" : "";
  const html = {
    side: `<h1>Files</h1>${PLACES.map(p => p ? `<div class="place ${p[1] === "Pictures" ? "on" : ""}">${Desk.icon(p[0], 16)}${p[1]}</div>` : '<div class="gap"></div>').join("")}<div id="foot">${(v.foot || VOID)(cs)}</div>`,
    head: `<div class="hb">${Desk.icon("arrow-left", 19)}</div><div class="path">Pictures</div>${(v.head || VOID)(cs)}${["search", "folder-plus", "layout-grid", "panel-right", "bot"].map(i => `<div class="hb">${Desk.icon(i, 19)}</div>`).join("")}`,
    list: FOLDER.map((f, i) => `<div class="row ${i === 1 ? "on" : ""}">${Desk.icon(f[0], 17)}<span>${f[1]}</span><em>${f[2]}</em><em>${f[3]}</em></div>`).join(""),
    under: (v.under || VOID)(cs, narrow), toast: said || (v.toast || VOID)(cs),
  };
  if (!$("main")) win.innerHTML = '<div id="side"></div><div id="main"><div id="head"></div><div id="list"></div><div id="under"></div></div><div id="toast"></div>';
  for (const [id, h] of Object.entries(html)) if ($(id).was !== h) { $(id).innerHTML = h; $(id).was = h; }
  // A's details stand beside the row, over the list, their foot level with it
  const beside = document.querySelector(".beside"); if (beside) { const r = beside.parentElement.getBoundingClientRect(); beside.style.left = r.right + 20 + "px"; beside.style.bottom = innerHeight - r.bottom + "px"; }
  $("notes").hidden = !S.notes;
  $("notes").innerHTML = `<h2>${v.name}</h2><p>${v.about}</p>${v.good ? `<h4>For</h4><p>${v.good}</p><h4>Against</h4><p>${v.bad}</p><h4>In all three</h4><p>Nothing for a copy of under two seconds. The time left comes once it is steady. When done: the usual toast with Undo.</p>` : ""}<h4>The demo</h4><p>The clock runs ten times too fast. Finish takes the first copy near its end; Storage is a network drive, so its upload follows.</p>`;
  const part = (name, id, options, on) => `<div class="choice"><span>${name}</span>${options.map(([k, t]) => `<button class="${k === on ? "on" : ""}" data-act="${id}:${k}">${t}</button>`).join("")}</div>`;
  const bottom = part("", "view", Object.entries(VIEWS).map(([k, x]) => [k, x.name]), S.view) + part("Copies", "copies", [[1, "1"], [2, "2"]], S.copies) + part("Names", "long", [["0", "Short"], ["1", "Long"]], S.long ? "1" : "0") + part("Window", "width", [["full", "Full"], ["860", "860"], ["560", "560"], ["420", "420"]], S.width)
    + `<div class="choice"><button data-act="finish">Finish</button><button data-act="again">Again</button><button class="${S.notes ? "on" : ""}" data-act="notes">Notes</button></div>`;
  if (Desk.bottom.left.was !== bottom) { Desk.bottom.left.innerHTML = bottom; Desk.bottom.left.was = bottom; }
}
function act(what) { const [id, arg] = what.split(":"); ACTS[id](arg); draw(); }
// pointerdown: the clock draws a part again several times a second, and a click whose button was replaced between press and
// release never comes
document.addEventListener("pointerdown", e => {
  const t = e.target.closest("[data-act], [data-card]");
  if (!t) { if (S.open !== null) { S.open = null; draw(); } } else if (t.dataset.act) act(t.dataset.act);
});
addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const all = Object.keys(VIEWS); if (e.key === "v") act("view:" + all[(all.indexOf(S.view) + 1) % all.length]); else if (e.key === "i") act("notes"); else if (e.key === "Escape") { S.open = null; draw(); }
});

if (VIEWS[params.get("view")]) S.view = params.get("view");
if (params.has("copies")) S.copies = +params.get("copies");
if (params.has("width")) S.width = params.get("width");
S.long = params.has("long"); if (params.get("notes") === "off") S.notes = false;
start(); if (params.has("up")) over(S.list[0]);
if (params.has("open")) S.open = +params.get("open");
draw(); addEventListener("resize", draw);
if (!params.has("still")) setInterval(() => {
  S.tick++; files();
  for (const c of S.list.slice()) { c.done = Math.min(c.total, c.done + (c.up ? 37 : c.speed * 4)); if (c.done >= c.total) { if (c.up) { S.list = S.list.filter(x => x !== c); S.open = null; said = "<span style=\"padding-right:12px\">All uploaded to " + c.to + "</span>"; clearTimeout(gone); gone = setTimeout(() => { said = ""; draw(); }, 4000); } else over(c); } }
  draw();
}, 400);
