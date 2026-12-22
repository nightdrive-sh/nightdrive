// The window: the sidebar's devices, the picked one's page in the three ways to choose from (index.html), the keys, and
// the demo's switches in the bottom bar.
"use strict";
const $ = (s, r = document) => r.querySelector(s), app = $("#window"), params = new URLSearchParams(location.search);
const S = { dev: LAUNCHKEY, picked: { launchkey: "knob6", xbox: "guide" }, open: false, undo: [], still: params.has("still") };
const SWITCHES = [
  { id: "view", name: "Device view", options: [["side", "1 Side"], ["card", "2 Card"], ["list", "3 List"]] },
  { id: "labels", name: "Actions on the device", options: [["names", "Names"], ["icons", "Icons"]] },
  { id: "studio", name: "Studio", options: [["closed", "Closed"], ["open", "Open"]], set: v => { LAUNCHKEY.held = v === "open"; } },
  { id: "game", name: "Game", options: [["off", "None"], ["on", "Running"]], set: v => { XBOX.held = v === "on"; } },
  { id: "width", name: "Window", options: [["full", "Full"], ["1400", "1400"], ["720", "720"], ["420", "420"]], set: v => { app.style.width = v === "full" ? "" : v + "px"; } },
];
const chosen = Object.fromEntries(SWITCHES.map(s => [s.id, s.options[0][0]]));
const control = () => S.dev.by[S.picked[S.dev.id]];

function side() {
  return `<nav class="side"><div class="logo">Controllers</div><div class="sec">Devices</div>${DEVICES.map((d, i) => `<div class="row${d === S.dev ? " on" : ""}" data-dev="${i}" title="${d.held ? "Held by " + d.owner : "Free: your actions are on"}">${Desk.icon(d.icon, 18)}<span>${d.short}</span><b class="${d.held ? "held" : ""}"><i></i>${d.held ? (d === XBOX ? "Game" : "Studio") : "Free"}</b></div>`).join("")}</nav><div class="veil" data-act="nav"></div>`;
}
function head() {
  const d = S.dev, n = Object.values(d.map).filter(Boolean).length;
  const sub = d.held ? `Held by ${d.owner}. Your actions come back when ${d === XBOX ? "the game ends" : "Studio closes"}.` : `Free · ${n} of ${d.controls.length} controls have an action`;
  return `<header class="head"><button class="hb navbtn" data-act="nav" title="Devices">${Desk.icon("panel-left", 18)}</button><div class="names"><div class="title">${d.name}</div><div class="sub${d.held ? " warn" : ""}">${sub}</div></div></header>`;
}
// The third way's list: every control in words, by group
function list() {
  const d = S.dev, groups = [...new Set(d.controls.map(c => c.group))];
  return `<div class="controls">${groups.map(g => `<section><h3>${g}</h3>${d.controls.filter(c => c.group === g).map(c => {
    const a = Live.action(d, c), run = a && a.id === "claude" && Live.run(d, c);
    return `<div class="crow${c === control() ? " on" : ""}" data-c="${c.id}"><i class="lamp" data-lamp="${c.id}"></i><span>${esc(c.name)}</span><em class="${a ? "" : "none"}">${a ? Desk.icon(a.icon, 15) : ""}<q>${esc(a ? a.name + (run ? ": " + run.name.split(":")[0] : "") : "No action")}</q></em>${Desk.icon("chevron-down", 14)}</div>`;
  }).join("")}</section>`).join("")}</div>`;
}
function draw() {
  const scroll = [".page", ".list"].map(s => ($(s, app) || {}).scrollTop || 0), v = chosen.view, c = control();
  app.dataset.view = v; app.classList.toggle("opened", S.open);
  app.innerHTML = side() + `<main class="main">${head()}<div class="page"><div class="stand">${Draw.build(S.dev, c.id)}</div>${v === "list" ? list() : ""}</div></main>`
    + (v === "side" || S.open ? `<aside class="picker">${Picker.html(S.dev, c)}</aside>` : "") + `<div class="toast"></div>`;
  $(".page", app).scrollTop = scroll[0]; if ($(".list", app)) $(".list", app).scrollTop = scroll[1];
  fit(); paint();
}
// The size class by the window's own width, the drawing's unit by its stand's, and the card beside its control
function fit() {
  const w = app.clientWidth; app.classList.toggle("compact", w < 1100); app.classList.toggle("drawer", w < 900); app.classList.toggle("narrow", w < 620);
  const stand = $(".stand", app), dev = $(".device", app), page = $(".page", app), narrow = w < 620, cs = getComputedStyle(page);
  const roomW = page.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), roomH = page.clientHeight - 24;
  const maxH = chosen.view === "list" ? Math.max(210, roomH * .46) : narrow ? 1e4 : roomH, zoom = narrow && S.dev === XBOX ? 1.6 : 1;
  const unit = Math.min(roomW * zoom / S.dev.w, maxH / S.dev.h, 1.35);
  dev.style.setProperty("--u", unit + "px"); dev.style.width = S.dev.w * unit + "px"; dev.style.height = S.dev.h * unit + "px";
  // Names need room: under this the drawing shows only icons, and an Xbox controller loses its labels' columns
  dev.classList.toggle("small", unit < .72); stand.classList.toggle("bare", zoom > 1);
  const card = $(".picker", app); if (!card || chosen.view === "side" || narrow) return;
  const anchor = chosen.view === "list" && $(".crow.on em", app) || $(".c.on", app) || $(`.c[data-c="${control().id}"]`, app), a = anchor.getBoundingClientRect(), o = app.getBoundingClientRect(), W = 330, H = Math.min(520, app.clientHeight - 24);
  const right = a.right - o.left + 14, left = a.left - o.left - W - 14;
  card.style.left = Math.max(12, right + W < app.clientWidth - 12 ? right : left) + "px"; card.style.height = H + "px";
  card.style.top = Math.max(12, Math.min(a.top - o.top - 40, app.clientHeight - H - 14)) + "px";
}
function paint() {
  const c = control(), open = chosen.view !== "card" || S.open; Draw.paint(app, S.dev, open ? c.id : S.keys ? c.id : "", chosen.labels);
  const p = $(".picker", app); if (p) Picker.paint(p, S.dev, c);
  app.querySelectorAll("[data-lamp]").forEach(e => { const l = S.dev.by[e.dataset.lamp].type === "pad" && Live.light(S.dev, S.dev.by[e.dataset.lamp]); e.style.background = l ? l.color : ""; e.dataset.light = l ? l.how : ""; });
}
let toastT; function toast(text, undo) {
  const t = $(".toast", app); t.innerHTML = `<span>${esc(text)}</span>${undo ? '<button data-act="undo">Undo</button>' : ""}`; t.classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => $(".toast", app).classList.remove("on"), 3200);
}
function pick(id, open = true) { S.picked[S.dev.id] = id; S.open = open && chosen.view !== "side" || (chosen.view === "side" && open); Picker.open(S.dev, control()); draw(); reveal(); }
function reveal() { const o = $(".opt.cur", app); if (o) { const l = $(".list", app); l.scrollTop = Math.max(0, o.offsetTop - l.offsetTop - l.clientHeight / 2); } }
function give(id) {
  const d = S.dev, c = control(), was = d.map[c.id] || ""; if (chosen.view !== "side") S.open = false;
  if (was !== id) { S.undo.push([d, c.id, was]); d.map[c.id] = id; }
  draw(); if (was !== id) toast(`${c.name}: ${id ? ACTION[id].name : "No action"}`, true);
}
function undo() { const u = S.undo.pop(); if (!u) return; const [d, c, was] = u; d.map[c] = was; S.dev = d; S.picked[d.id] = c; Picker.open(d, d.by[c]); draw(); toast(`${d.by[c].name}: ${was ? ACTION[was].name : "No action"} again`); }
function device(i) { if (!DEVICES[i]) return; S.dev = DEVICES[i]; S.open = false; app.classList.remove("nav"); Picker.open(S.dev, control()); draw(); reveal(); }
function choose(id, v) {
  const s = SWITCHES.find(x => x.id === id); if (!s || !s.options.some(o => o[0] === v)) return;
  chosen[id] = v; if (s.set) s.set(v); if (id === "view") S.open = false; switches(); draw(); reveal();
}
function switches() { Desk.bottom.left.innerHTML = SWITCHES.map(s => `<div class="choice"><span>${s.name}</span>${s.options.map(o => `<button class="${chosen[s.id] === o[0] ? "on" : ""}" data-s="${s.id}" data-v="${o[0]}">${o[1]}</button>`).join("")}</div>`).join(""); }
function press(c) { const e = $(`.c[data-c="${c.id}"]`, app), said = c.for === "press" ? Live.press(S.dev, c) : `${c.name}: turn it with the wheel or by dragging`; if (e) { e.classList.add("hit"); setTimeout(() => e.classList.remove("hit"), 140); } paint(); toast(said); }

// The nearest control in a direction on the drawing, for the arrows
function step(dx, dy) {
  const c = control(), x = c.x + c.w / 2, y = c.y + c.h / 2; let best = null, score = 1e9;
  S.dev.controls.forEach(o => {
    const ox = o.x + o.w / 2 - x, oy = o.y + o.h / 2 - y, along = ox * dx + oy * dy, off = Math.abs(ox * dy) + Math.abs(oy * dx);
    if (o !== c && along > 4 && along + 2.5 * off < score) { best = o; score = along + 2.5 * off; }
  });
  S.keys = true; if (best) pick(best.id, chosen.view === "side" ? true : false);
}

// --- The pointer: a click picks, a drag or the wheel turns, as a hand on the device would
let drag = null;
app.addEventListener("pointerdown", e => { const c = e.target.closest(".c"); if (c && S.dev.by[c.dataset.c].for === "turn") drag = { c: S.dev.by[c.dataset.c], y: e.clientY, moved: false }; });
addEventListener("pointermove", e => { if (!drag) return; const by = Math.round((drag.y - e.clientY) / 1.5); if (by) { drag.y -= by * 1.5; drag.moved = true; Live.turn(S.dev, drag.c, by); paint(); } });
addEventListener("pointerup", () => { const d = drag; drag = null; if (d && d.moved) { S.dragged = true; setTimeout(() => { S.dragged = false; }); } });
app.addEventListener("wheel", e => { const el = e.target.closest(".c"), c = el && S.dev.by[el.dataset.c]; if (!c || c.for !== "turn") return; e.preventDefault(); Live.turn(S.dev, c, e.deltaY < 0 ? 3 : -3); paint(); }, { passive: false });
app.addEventListener("input", e => { if (e.target.tagName !== "INPUT") return; Picker.query = e.target.value; Picker.at = 0; $(".list", app).innerHTML = Picker.list(S.dev, control()); paint(); });
document.addEventListener("click", e => {
  const t = s => e.target.closest(s); let b; if (S.dragged) return;
  if ((b = t("[data-s]"))) return choose(b.dataset.s, b.dataset.v);
  if (!app.contains(e.target)) return;
  S.keys = false;
  if ((b = t("[data-act]"))) { const a = b.dataset.act; if (a === "nav") app.classList.toggle("nav"); if (a === "undo") undo(); if (a === "close") { S.open = false; draw(); } return; }
  if ((b = t("[data-dev]"))) return device(+b.dataset.dev);
  if ((b = t("[data-pick]"))) return give(b.dataset.pick);
  if ((b = t("[data-c]"))) return pick(b.dataset.c);
  if (!t(".picker") && S.open) { S.open = false; draw(); }
});
addEventListener("keydown", e => {
  if (["Shift", "Control", "Meta", "Alt"].includes(e.key)) return;
  const keys = $("#keys"), typing = e.target.tagName === "INPUT", k = e.key;
  if (keys.classList.contains("on") || (k === "?" && !typing)) { e.preventDefault(); keys.classList.toggle("on"); return; }
  if ((e.metaKey || e.ctrlKey) && k === "z") { e.preventDefault(); return undo(); }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (k === "Escape") { if (typing) e.target.blur(); if (S.open) { S.open = false; draw(); } return; }
  if (typing) {
    const rows = Picker.rows(control());
    if (k === "ArrowDown" || k === "ArrowUp") { e.preventDefault(); Picker.at = Math.max(0, Math.min(rows.length - 1, Picker.at + (k === "ArrowDown" ? 1 : -1))); $(".list", app).innerHTML = Picker.list(S.dev, control()); paint(); reveal(); }
    if (k === "Enter" && rows.length) { e.preventDefault(); const a = rows[Picker.at]; give(a ? a.id : ""); }
    return;
  }
  const to = { ArrowLeft: [-1, 0], h: [-1, 0], ArrowRight: [1, 0], l: [1, 0], ArrowUp: [0, -1], k: [0, -1], ArrowDown: [0, 1], j: [0, 1] }[k];
  if (to) { e.preventDefault(); return step(...to); }
  if (k === "Enter" || k === "/") { e.preventDefault(); pick(control().id); const i = $(".picker input", app); if (i) i.focus(); }
  if (k === " ") { e.preventDefault(); press(control()); }
  if (k === "+" || k === "-") { Live.turn(S.dev, control(), k === "+" ? 3 : -3); paint(); }
  if (k === "d") give("");
  if (k === "1" || k === "2") device(+k - 1);
  if (k === "v") { const o = SWITCHES[0].options.map(x => x[0]); choose("view", o[(o.indexOf(chosen.view) + 1) % 3]); }
});
new ResizeObserver(fit).observe(app);

SWITCHES.forEach(s => { if (params.get(s.id)) choose(s.id, params.get(s.id)); });
if (params.get("dev") === "xbox") S.dev = XBOX;
Picker.open(S.dev, control()); switches(); draw(); reveal();
if (params.get("pick") && S.dev.by[params.get("pick")]) pick(params.get("pick"));
if (!S.still) setInterval(() => { Live.tick(); paint(); }, 3200);
