// Studio's songs on the page (#5328, protocol.md › Studio): the songs Studio exported for the Hub, every computer's,
// newest first, each with its length and when it changed, and a play/pause button; the one playing gets a position
// bar to drag and its time. Over the whole screen, as Notes, in the apps' frame (appframe.js); its sidebar has All
// songs and, once the Hub brought songs from more than one computer, each computer's. The home's Studio card
// (tilecards.js) opens it and says how many there are.
// Control, first in the sidebar where the computer has Studio, is the song open there under one's fingers (#5727,
// studiocontrol.js), a page over this one with a step of its own in the history.
// The songs are on the computer (its Hub folder, studioview.py), so the view needs it on; one plays through the
// page's own <audio>, which asks for it in byte ranges (media.py), so it plays on the device, not on the computer.
import { esc, get } from "./api.js";
import { rewrite } from "./keepplace.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { linkTrouble } from "./viewhead.js";
import { clock } from "./region.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { returning, until } from "./returnto.js";

const LOOK_MS = 30000;          // how often the open view asks again: a song exported meanwhile shows within this
export const data = { loaded: false, songs: [], hosts: 0, control: false, error: "" };
const listeners = [];
export function onStudio(fn) { listeners.push(fn); }
let view = null;                // { el, host: "" (all) or a computer's, drawer, control: closes the open Control page }
let Control = null;             // studiocontrol.js, fetched with the first open view: with Studio's own code it is a dozen files
let lastLook = 0;
const audio = new Audio();
audio.preload = "metadata";
let playing = null;             // the song's id the player has
let dragging = false;           // the position bar under a finger: the player's ticks leave it alone

export async function load() {
  try {
    const got = await get("/api/studio");
    data.songs = got.songs || [];
    data.hosts = got.hosts || 0;
    data.control = !!got.control;
    data.error = "";
  } catch {
    data.error = data.loaded ? "" : "The computer didn't answer";
  }
  data.loaded = true;
  for (const fn of listeners) fn();
  render();
}

// "2:34"
export function length(s) {
  if (typeof s !== "number" || !isFinite(s)) return "";
  const t = Math.round(s);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

// "13:31" today, "Yesterday", "Thu" this week, else "19 Nov" (as the Notes list)
function when(epoch) {
  const t = new Date(epoch * 1000), today = new Date();
  today.setHours(0, 0, 0, 0);
  const day = 864e5;
  if (t >= today) return clock(t);
  if (t >= today - day) return "Yesterday";
  if (t >= today - 6 * day) return t.toLocaleDateString("en-GB", { weekday: "short" });
  const opts = { day: "numeric", month: "short" };
  if (t.getFullYear() !== today.getFullYear()) opts.year = "numeric";
  return t.toLocaleDateString("en-GB", opts);
}

export function openStudio() {
  if (view) return;
  history.pushState({ studio: true }, "");
  const el = document.createElement("div");
  el.className = "detail studio";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({ title: "Studio", label: "Computers", body: '<div class="af-list srows"></div>' });
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, host: "", drawer: frame(el.querySelector(".af-app")) };
  el.addEventListener("click", click);
  el.addEventListener("input", seek);
  el.addEventListener("change", () => { dragging = false; });
  // Not from Control: a finger on the slider by the edge would leave it in the middle of playing
  edgeSwipe(el, back, { when: () => !view?.control });
  el.addEventListener("leave", away);     // the top bar's ← (viewbar.js)
  shown = { side: "", rows: "" };
  render();
  load();
  Control || import("./studiocontrol.js").then(m => { Control = m; render(); }).catch(() => {});
}

function openControl() {
  if (view.control) return;
  if (!history.state?.control) history.pushState({ studio: true, control: true }, "");     // there already: Forward
  audio.pause();
  view.el.classList.add("control");
  document.body.classList.add("studio-control");
  view.control = Control.open(view.el, back);
}
function closeControl() {
  view.control?.();
  view.control = null;
  view.el.classList.remove("control");
  document.body.classList.remove("studio-control");
}

function back() {
  if (history.state?.studio) history.back(); else shut();
}
// The top bar's ← leaves the view from Control too, over the songs under it
function away() {
  if (view?.control && history.state?.control) history.go(-2); else back();
}
addEventListener("popstate", () => {
  // A step of a view that is gone (a reload, Forward) is nothing to go back to
  if (!view) { if (history.state?.studio) history.replaceState(null, ""); return; }
  if (!history.state?.studio) return shut();
  if (!history.state.control) closeControl(); else if (Control) openControl();
});

// Over the page's own Reload (returnto.js)
returning("studio", {
  on: s => !!s.studio,
  now: () => view && ({ host: view.host, page: view.control ? Control.pageShown() : "" }),
  async open({ host, page }) {
    openStudio();
    if (host && await until(() => data.loaded) && view && data.songs.some(s => s.host === host)) { view.host = host; render(); }
    if (page && await until(() => Control && data.loaded) && view && data.control) { Control.pageShown(page); openControl(); }
  },
});

function shut() {
  if (!view) return;
  closeControl();
  leave(view.el);
  view = null;
  audio.pause();      // leaving the view stops it: nothing else on the page shows it playing
}

// MARK: The list

function sideHtml() {
  const row = (host, label, count) => `<button class="af-row${view.host === host ? " on" : ""}" data-host="${esc(host)}">
    ${glyph(host ? "monitor" : "keyboard-music")}<span>${esc(label)}</span><b>${count || ""}</b></button>`;
  const hosts = [...new Set(data.songs.map(s => s.host))].sort();
  const control = Control?.available && data.control ? `<button class="af-row" data-control>${glyph("sliders-vertical")}<span>Control</span><b></b></button>` : "";
  return control + row("", "All songs", data.songs.length) + (hosts.length > 1 ? `<div class="af-sec">Computers</div>` +
    hosts.map(h => row(h, h, data.songs.filter(s => s.host === h).length)).join("") : "");
}

function rowsHtml() {
  if (!data.loaded) return `<div class="af-empty">Loading…</div>`;
  if (data.error) return `<div class="af-empty">${esc(data.error)}</div>`;
  const list = data.songs.filter(s => !view.host || s.host === view.host);
  if (!list.length) {
    return `<div class="af-empty">No songs yet. Studio puts a song here a minute after it is saved, with Sync songs
      to Hub on in its songs (⌘O).</div>`;
  }
  const many = data.hosts > 1 && !view.host;
  return list.map(s => {
    const on = s.id === playing, play = on && !audio.paused;
    const sub = [length(s.seconds), many ? s.host : ""].filter(Boolean).join(" · ");
    return `<div class="af-item srow${on ? " on" : ""}" data-id="${esc(s.id)}">
      <button class="splay" aria-label="${play ? "Pause" : "Play"} ${esc(s.name)}">${glyph(play ? "pause" : "play")}</button>
      <span class="af-t"><b>${esc(s.name)}</b><span>${esc(sub || " ")}</span>
      ${on ? `<span class="sseek"><input type="range" class="spos" min="0" max="${Math.max(1, Math.round((s.seconds || audio.duration || 1) * 10))}"
        value="${Math.round(audio.currentTime * 10)}" aria-label="Position"><span class="stime">${length(audio.currentTime)}</span></span>` : ""}</span>
      <span class="swhen">${esc(when(s.changed))}</span></div>`;
  }).join("");
}

let shown = { side: "", rows: "" };
function render() {
  if (!view) return;
  const { el } = view;
  const side = sideHtml(), rows = rowsHtml();
  if (side !== shown.side) rewrite(el.querySelector(".af-rows"), side);
  if (rows !== shown.rows && !dragging) rewrite(el.querySelector(".srows"), rows);
  shown = { side, rows: dragging ? shown.rows : rows };
  const n = data.songs.filter(s => !view.host || s.host === view.host).length;
  setHead(el, esc(view.host || "All songs"), data.loaded && !data.error ? `${n} song${n === 1 ? "" : "s"}` : "");
  linkTrouble(el, data.error && `Studio: ${data.error}`, !!data.error);
}

// The playing row's bar and time follow the player without drawing the list again
function tick() {
  if (!view || dragging) return;
  const bar = view.el.querySelector(".spos"), time = view.el.querySelector(".stime");
  if (bar) bar.value = Math.round(audio.currentTime * 10);
  if (time) time.textContent = length(audio.currentTime);
}
audio.addEventListener("timeupdate", tick);
for (const e of ["play", "pause", "ended", "loadedmetadata"]) audio.addEventListener(e, render);
audio.addEventListener("error", () => { if (playing) { playing = null; render(); } });

function toggle(id) {
  const song = data.songs.find(s => s.id === id);
  if (!song) return;
  if (playing === id) {
    if (audio.paused) audio.play().catch(() => {}); else audio.pause();
    return;
  }
  playing = id;
  audio.src = song.url;
  audio.play().catch(() => {});
  render();
}

function seek(e) {
  if (!e.target.classList.contains("spos")) return;
  dragging = true;
  audio.currentTime = e.target.value / 10;
  const time = view.el.querySelector(".stime");
  if (time) time.textContent = length(audio.currentTime);
}

function click(e) {
  if (!view || view.control) return;                       // Control's taps are its own
  if (e.target.closest(".af-head [data-back]")) return back();
  if (e.target.closest("[data-control]")) { view.drawer(false); return openControl(); }
  if (e.target.closest(".af-menu, .af-scrim")) return;     // the drawer's (appframe.js)
  const nav = e.target.closest(".af-row[data-host]");
  if (nav) { view.host = nav.dataset.host; view.drawer(false); return render(); }
  if (e.target.closest(".sseek")) return;                  // the bar: a drag, not a tap on the row
  const row = e.target.closest(".srow");
  if (row) toggle(row.dataset.id);
}

setInterval(() => {
  if (view && document.visibilityState === "visible" && Date.now() - lastLook >= LOOK_MS) { lastLook = Date.now(); load(); }
}, 1000);
