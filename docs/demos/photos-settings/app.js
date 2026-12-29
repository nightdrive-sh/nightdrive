// The state, Photos' window behind the card, the clicks, the keys and the bottom bar's choices
"use strict";
const $ = id => document.getElementById(id), P = new URLSearchParams(location.search), STILL = P.has("still");
const S = { way: "d", page: "cloud", cloud: "first", apple: "on", width: "1400", sub: "", open: true, notes: true, auto: true, appleAuto: true, limit: 600, set: 600, asking: false,
            pick: "", picked: "day", day: "2026-12-27", looking: false, found: false, changing: false, sign: null };
const fresh = () => ({ busy: "", wrong: "", digits: "", sms: false });
S.sign = fresh();
let later = 0, toasting = 0;
const wait = (ms, then) => { clearTimeout(later); if (!STILL) later = setTimeout(() => { then(); draw(); }, ms); };
const calm = () => { clearTimeout(later); Object.assign(S, { asking: false, looking: false, found: false, changing: false, pick: "", sign: fresh() }); };
function toast(t) { $("toast").textContent = t; clearTimeout(toasting); toasting = setTimeout(() => { $("toast").textContent = ""; }, 3500); }
const ask = () => { S.asking = true; S.limit = S.set; };
function answer(what) {         // Apple's, in its own time
  const g = S.sign; g.busy = what; g.wrong = "";
  wait(2500, () => {
    g.busy = "";
    if (what === "sms" || what === "show") { g.sms = what === "sms"; g.digits = ""; }
    else if (S.apple === "password") S.apple = "code";
    else if (g.digits === "000000") { g.wrong = "That wasn’t the code."; g.digits = ""; }
    else { calm(); S.apple = "choose"; }
  });
}
const ACTS = {
  way: v => { calm(); S.way = v; S.sub = ""; S.open = true; }, page: v => { calm(); S.page = v; if (S.way === "d") S.sub = v; S.open = true; }, width: v => { S.width = v; }, notes: () => { S.notes = !S.notes; },
  state: v => { calm(); S[S.page === "cloud" ? "cloud" : "apple"] = v; S.open = true; if (S.way === "c" || S.way === "d") S.sub = S.page === "cloud" && v !== "error" && !(S.way === "d" && v === "ok") ? "room" : S.page; if (v === "day") S.day = ""; if (v === "choose") S.day = ""; else S.day = S.day || "2026-12-27"; },
  sub: v => { calm(); S.sub = v === "overview" ? "" : v; if (S.sub) S.page = v === "icloud" ? "icloud" : "cloud"; }, close: () => { calm(); S.open = false; }, open: () => { S.open = true; },
  auto: () => { S.auto = !S.auto; }, appleAuto: () => { S.appleAuto = !S.appleAuto; }, details: () => toast("Opens Photos Cloud’s details, as now"),
  room: () => { if (S.cloud === "room") { S.cloud = "ok"; S.asking = false; } else if (S.asking) S.asking = false; else ask(); }, ask, roomNo: () => { S.asking = false; },
  roomYes: () => { S.set = S.limit; S.cloud = "room"; S.asking = false; }, less: () => { S.limit = Math.max(20, S.limit - 20); }, more: () => { S.limit += 20; },
  read: () => { S.cloud = "reading"; wait(5000, () => { S.cloud = "ok"; }); },
  signOpen: () => { calm(); S.page = "icloud"; S.sub = "icloud"; S.apple = "password"; }, signBack: () => { const code = S.apple === "code"; calm(); S.apple = code ? "password" : "out"; }, signOut: () => { calm(); S.apple = "out"; toast("Asks first, as now. Signed out of iCloud"); },
  signNext: () => { if (!S.sign.busy && (S.apple === "password" || S.sign.digits.length === 6)) answer("next"); }, sms: () => answer("sms"), show: () => answer("show"),
  fetch: () => { S.apple = "fetching"; wait(5000, () => { S.apple = "on"; }); }, fetchStop: () => { clearTimeout(later); S.apple = "on"; },
  change: () => { S.changing = true; S.pick = S.picked; }, keep: () => calm(), pick: v => { if (v !== S.pick) { clearTimeout(later); Object.assign(S, { pick: v, looking: false, found: false }); if (v === "day" && !S.changing) S.day = ""; } },
  look: () => { S.looking = true; wait(2500, () => { S.looking = false; S.found = true; }); }, unlook: () => { clearTimeout(later); S.looking = false; },
  start: () => { const p = S.pick; calm(); S.picked = p; S.day = S.day || "2026-12-29"; S.apple = p === "new" ? "on" : "fetching"; if (p !== "new") wait(5000, () => { S.apple = "on"; }); }, none: () => {},
};
const TINTS = [265, 210, 28, 145, 320, 190, 48, 240, 12, 95];
$("behind").innerHTML = `<nav><h1>Photos</h1>${["Timeline", "iCloud", "Trips", "Trash"].map((t, i) => `<div class="${i ? "" : "on"}">${Desk.icon(["images", "folder", "folder", "trash-2"][i], 16)}${t}</div>`).join("")}<button data-act="open">${Desk.icon("sliders-horizontal", 15)}Settings</button></nav><main>${Array.from({ length: 60 }, (_, i) => `<i style="background:linear-gradient(${i * 47}deg, hsl(${TINTS[i % 10]} 34% 34%), hsl(${TINTS[(i * 3 + 1) % 10]} 38% 20%))"></i>`).join("")}</main>`;

// An icon's top is its title's: what is drawn of it, as each has its own empty room in its box, level with the capitals
const ink = document.createElement("canvas").getContext("2d");
function level() {
  if (S.way === "now") return;
  for (const mark of document.querySelectorAll("#card .row > .line > svg:first-child, #card .row > .line > .glyph svg, #card .row > .line > .radio, #card .hero > svg")) {
    const title = mark.closest(".line, .hero").querySelector("b"), css = getComputedStyle(title), words = document.createRange();
    if (!mark.getClientRects().length) continue;
    const hold = mark.closest(".glyph") || mark; hold.style.alignSelf = "flex-start"; hold.style.marginTop = "0";
    ink.font = `${css.fontWeight} ${css.fontSize} ${css.fontFamily}`; words.selectNodeContents(title);
    const m = ink.measureText("H"), capitals = words.getClientRects()[0].top + m.fontBoundingBoxAscent - m.actualBoundingBoxAscent, box = mark.getBoundingClientRect();
    const drawn = mark.tagName === "svg" ? (mark.getBBox().y - parseFloat(getComputedStyle(mark).strokeWidth) / 2) * box.height / 24 : 0;
    hold.style.marginTop = capitals - box.top - drawn + "px";
  }
}
function draw() {
  const signing = S.page === "icloud" && (S.apple === "password" || S.apple === "code"), W = WAYS[S.way], w = $("window");
  w.style.width = S.width + "px"; w.className = +S.width < 480 ? "narrow" : "";
  $("scrim").hidden = !S.open;
  const html = !S.open ? "" : signing ? signIn() : W.draw(), card = $("card");
  if (card.was !== html) {
    const at = document.activeElement && card.contains(document.activeElement) ? document.activeElement.id : "";
    card.innerHTML = html; card.was = html; card.className = W.wide && !signing ? "wide" : "";
    const f = S.sign.busy ? null : S.apple === "code" && signing ? $("code") : signing ? $(at || "password") : S.asking ? $("limit") : null;
    if (f) { f.focus(); if (f.id === "limit" && at !== "limit") f.select(); else if (f.type !== "date") f.setSelectionRange(f.value.length, f.value.length); }
  }
  level();
  $("notes").hidden = !S.notes;
  $("notes").innerHTML = `<h2>${W.name}</h2><p>${W.about}</p>${W.good ? `<h5>For</h5><p>${W.good}</p><h5>Against</h5><p>${W.bad}</p><h5>In all of them</h5><p>The limit is asked when freeing up space is turned on, with what stays and what goes. Try one under ${FIXED} GB.</p><p>Which photos to download has nothing chosen ready.</p><p>The sign-in: six boxes for the code, and everything waits while Apple does.</p>` : ""}<h5>The demo</h5><p>The states are in the bottom bar, and the buttons work. Any code but 000000 is right.</p>`;
  const part = (id, options, on) => `<div class="choice">${options.map(([k, t]) => `<button class="${k === on ? "on" : ""}" data-act="${id}:${k}">${t}</button>`).join("")}</div>`;
  Desk.bottom.left.innerHTML = part("way", Object.entries(WAYS).map(([k, v]) => [k, v.name]), S.way) + part("page", TABS, S.page) + part("state", STATES[S.page], S.page === "cloud" ? S.cloud : S.apple) + part("width", [["1400", "1400"], ["420", "420"]], S.width) + part("notes", [["", "Notes"]], S.notes ? "" : null);
}
function act(what) { const i = what.indexOf(":"); ACTS[i < 0 ? what : what.slice(0, i)](i < 0 ? "" : what.slice(i + 1)); draw(); }
document.addEventListener("click", e => { const t = e.target.closest("[data-act]"); if (t && !t.disabled && !(e.target.id === "day")) act(t.dataset.act); });
document.addEventListener("input", e => {
  const t = e.target, digits = t.value.replace(/\D/g, "");
  if (t.id === "code") { S.sign.digits = digits.slice(0, 6); S.sign.wrong = ""; draw(); } else if (t.id === "limit") { S.limit = +digits || 0; draw(); } else if (t.id === "day") { S.day = t.value; S.found = false; draw(); }
});
document.fonts.ready.then(level); addEventListener("resize", level);
addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const typing = e.target.tagName === "INPUT", key = { Enter: "enter", Escape: "esc" }[e.key] || (typing ? "" : e.key.toLowerCase());
  const b = key && $("card").querySelector(`[data-cap="${key}"]:not(:disabled)`);
  if (b) { e.preventDefault(); act(b.dataset.act); } else if (key === "esc") act(S.way === "c" && S.sub ? "sub:" : "close");
  else if (typing) return;
  else if (e.key.startsWith("Arrow") && S.way === "d") { const all = PAGES.map(p => p[0]), i = all.indexOf(pageD()) + (e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 1); if (all[i]) act("sub:" + all[i]); }
  else if (e.key.startsWith("Arrow") && S.way !== "c") act("page:" + (e.key === "ArrowLeft" ? "cloud" : "icloud"));
  else if (key === "v") { const all = Object.keys(WAYS); act("way:" + all[(all.indexOf(S.way) + 1) % all.length]); } else if (key === "n") act("notes");
});

for (const k of ["way", "page", "cloud", "apple", "width", "sub"]) if (P.has(k)) S[k] = P.get(k);
if (S.apple === "choose") S.day = "";
if (P.has("limit")) { S.asking = true; S.limit = +P.get("limit"); }
if (P.has("pick")) { S.pick = P.get("pick"); if (S.pick === "day") S.day = "2026-12-27"; } if (P.has("found")) S.found = true;
if (P.has("busy")) { S.sign.busy = "next"; S.sign.digits = "482913"; } if (P.has("wrong")) S.sign.wrong = "That wasn’t the code.";
if (P.get("notes") === "off") S.notes = false;
draw();
