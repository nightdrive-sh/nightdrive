// Forge's print on the page (#5499, protocol.md › Forge): the phone's PrintingView. The home's Forge card (tilecards.js)
// shows only while the state has `forge` (forgeview.py: printing, paused, done on the bed or waiting for its time) and
// opens this over the whole screen: the camera, how far it is, the time left and when it is ready, the layers and the
// heat, with Pause (Go on) and Stop at the head's end as in the desktop's window; a print waiting for its time has
// Cancel instead. Stop and Cancel ask first. It all goes through `nightforge` on the computer, never to OctoPrint.
// The camera is a still every CAMERA_MS, as the desktop's (Camera.qml), and "live" while they keep coming; without a
// camera, the print's own picture, else Forge's box.
import { ask, esc, post, store, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { clock } from "./region.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { returning } from "./returnto.js";

const CAMERA_MS = 2000;         // between stills while the view is open
const NO_CAMERA_MS = 30000;     // … and between asks of a printer that has none
const LIVE_MS = 10000;          // a still older than this is told by its age, not "live"

let view = null;                // { el, timer, none, at, shown }

// "1 h 20 min" (Store.qml duration)
export function duration(s) {
  if (typeof s !== "number" || !isFinite(s)) return "?";
  const m = Math.max(1, Math.round(s / 60));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`;
}

// A time ahead, epoch ms: "18:48", with the weekday when it is a day or more away (Store.qml when)
function when(ms) {
  const d = new Date(ms), time = clock(d);
  return ms - Date.now() < 864e5 ? time : `${d.toLocaleDateString("en-GB", { weekday: "short" })} ${time}`;
}

const pct = f => `${Math.floor(f.progress || 0)} %`;

// The home card's line (tilecards.js): "22 % · 1 h 20 min", "22 % · paused", "Ready", "Starts 23:10"
export function cardLine(f) {
  if (!f) return "";
  if (f.state === "waiting") return f.waiting?.start ? `Starts ${when(f.waiting.start * 1000)}` : "Waits for its time";
  if (f.state === "done") return "Ready on the bed";
  if (f.state === "paused") return `${pct(f)} · paused`;
  return f.left == null ? pct(f) : `${pct(f)} · ${duration(f.left)}`;
}

const copies = n => n === 1 ? "1 copy" : `${n} copies`;

// The head's line under the name: "Printing · 1 copy · PLA" (PrintingView's subtitle)
function subtitle(f) {
  const word = { printing: "Printing", paused: "Paused", done: "Done", waiting: "Waits" }[f.state] || "";
  const amount = f.models ? `${f.models} models` : f.copies ? copies(f.copies) : "";
  return [word, amount, (f.material || "").toUpperCase()].filter(Boolean).join(" · ");
}

function heat(t) {
  if (!t || t.actual == null) return "";
  return `${Math.round(t.actual)}${t.target && Math.abs(t.actual - t.target) > 3 ? ` / ${Math.round(t.target)}` : ""} °C`;
}

const number = (value, what) => value ? `<div class="fg-num"><b>${esc(value)}</b><span>${esc(what)}</span></div>` : "";

function actionsHtml(f) {
  if (!f) return "";
  if (f.state === "waiting") return `<button class="pill af-add" data-do="cancel">${glyph("x")}<span>Cancel</span></button>`;
  if (f.state !== "printing" && f.state !== "paused") return "";
  const paused = f.state === "paused";
  return `<button class="pill af-add${paused ? " main" : ""}" data-do="${paused ? "resume" : "pause"}">${glyph(paused ? "play" : "pause")}<span>${paused ? "Go on" : "Pause"}</span></button>
    <button class="pill af-add danger" data-do="stop">${glyph("square")}<span>Stop</span></button>`;
}

function infoHtml(f) {
  if (!f) return `<div class="af-empty">Nothing is printing now.</div>`;
  if (f.state === "waiting") {
    const w = f.waiting || {};
    return `<div class="fg-nums">${number(w.start ? when(w.start * 1000) : "", "starts")}${number(w.ready ? when(w.ready * 1000) : "", "ready")}</div>
      <div class="fg-note">${w.by === "here" ? "Keep this computer on: it starts the print." : "This computer may sleep: the printer's starts it."}</div>`;
  }
  const paused = f.state === "paused", known = f.left != null;
  const left = f.state === "done" ? number("Ready", "on the bed") :
    number(known ? duration(f.left) : "…", !known ? "working out the time" : paused ? "left" : `left · ready ${when(Date.now() + f.left * 1000)}`);
  return `<div class="fg-bar${paused ? " paused" : ""}"><i style="width:${Math.min(100, Math.max(0, f.progress || 0))}%"></i></div>
    <div class="fg-pct">${pct(f)}</div>
    <div class="fg-nums">${left}${number(f.layers ? `${f.layer} / ${f.layers}` : "", "layers")}
      ${number(heat(f.nozzle), "nozzle")}${number(heat(f.bed), "bed")}</div>`;
}

export function openForge() {
  if (view) return;
  history.pushState({ forge: true }, "");
  const el = document.createElement("div");
  el.className = "detail forge";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({ title: "Forge", label: "Forge", cls: "fg-app", actions: '<span class="fg-acts"></span>',
    body: `<div class="af-list fg-page"><div class="fg-cam"><img alt="" hidden><span class="fg-box">${glyph("box")}</span>
      <span class="fg-live" hidden><i></i><span></span></span></div><div class="fg-info"></div></div>` });
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, timer: 0, none: false, at: 0, shown: {} };
  el.addEventListener("click", click);
  edgeSwipe(el, back);
  el.addEventListener("leave", back);     // the top bar's ← (viewbar.js)
  render();
  look();
}

function back() {
  if (history.state?.forge) history.back(); else shut();
}
addEventListener("popstate", () => { if (view && !history.state?.forge) shut(); });

returning("forge", { on: s => !!s.forge, now: () => view && {}, open: () => openForge() });      // over the page's own Reload

function shut() {
  if (!view) return;
  clearTimeout(view.timer);
  leave(view.el);
  view = null;
}

// Parts are written only when they changed: a state comes every second and a rewrite would restart a tap's :active
function put(sel, html) {
  const part = view.el.querySelector(sel);
  if (part && view.shown[sel] !== html) { view.shown[sel] = html; rewrite(part, html); }
}

function render() {
  if (!view) return;
  const f = store.state?.forge || null;
  setHead(view.el, esc(f?.name || "Forge"), f ? esc(subtitle(f)) : "");
  put(".fg-acts", actionsHtml(f));
  put(".fg-info", infoHtml(f));
  view.el.querySelector(".fg-info").classList.toggle("waiting", f?.state === "waiting");
  liveMark();
}

// The pill on the picture: "live" while stills keep coming, else how old the last one is
function liveMark() {
  const mark = view.el.querySelector(".fg-live");
  const age = Date.now() - view.at;
  mark.hidden = !view.at;
  mark.classList.toggle("on", age < LIVE_MS);
  mark.lastElementChild.textContent = age < LIVE_MS ? "live" : `${duration(age / 1000)} ago`;
}

// The camera's next still, read into an image first so the last stays until it is there (no flash between); a 404:
// no camera, so the print's own picture once, and the camera asked again only now and then
function look() {
  if (!view) return;
  const f = store.state?.forge;
  if (!f || f.state === "waiting") return showPicture(f);      // an old still is never shown as the bed of now
  const next = new Image(), mine = view;
  next.onload = () => {
    if (view !== mine) return;
    const img = view.el.querySelector(".fg-cam img");
    img.src = next.src;
    img.hidden = false;
    view.el.querySelector(".fg-cam").classList.add("photo");
    view.el.querySelector(".fg-box").hidden = true;
    view.none = false;
    view.at = Date.now();
    liveMark();
    view.timer = setTimeout(look, CAMERA_MS);
  };
  next.onerror = () => {
    if (view !== mine) return;
    view.none = true;
    if (!view.at) showPicture(f);
    liveMark();
    view.timer = setTimeout(look, NO_CAMERA_MS);
  };
  next.src = `/api/forge/camera?t=${Date.now()}`;
}

function showPicture(f) {
  const img = view.el.querySelector(".fg-cam img"), box = view.el.querySelector(".fg-box");
  view.el.querySelector(".fg-cam").classList.remove("photo");
  if (f?.picture) {
    img.onerror = () => { img.hidden = true; box.hidden = false; };
    img.src = `/api/forge/picture?n=${encodeURIComponent(f.name)}`;
    img.hidden = false;
    box.hidden = true;
  } else {
    img.hidden = true;
    box.hidden = false;
  }
  if (!f || f.state === "waiting") view.timer = setTimeout(look, NO_CAMERA_MS);
}

const ASKS = {
  stop: f => [`Stop printing ${f.name || "it"}?`, `${pct(f)} of it is done, and it can't go on from there later.`, "Stop"],
  cancel: f => [`Don't print ${f.name || "it"}?`, "It won't start at its time.", "Don't print"],
};
const DID = { pause: "Paused", resume: "Going on with", stop: "Stopped", cancel: "Won't print" };

async function act(what, button) {
  const f = store.state?.forge;
  if (!f) return;
  if (ASKS[what]) {
    const [title, text, yes] = ASKS[what](f);
    if (!await ask(title, text, yes, true)) return;
  }
  button.disabled = true;
  try {
    // Stop and Cancel name the print asked about: the server refuses when another is there by now
    const name = what === "cancel" ? f.waiting?.name : ASKS[what] ? f.name : undefined;
    if (await post(`/api/forge/${what}`, name === undefined ? {} : { name })) toast(`${DID[what]} ${f.name || "the print"}`);
  } finally {
    button.disabled = false;
  }
}

function click(e) {
  if (!view) return;
  if (e.target.closest(".af-head [data-back]")) return back();
  const b = e.target.closest("[data-do]");
  if (b && !b.disabled) act(b.dataset.do, b);
}

subscribe(render);
setInterval(() => { if (view) liveMark(); }, 1000);
