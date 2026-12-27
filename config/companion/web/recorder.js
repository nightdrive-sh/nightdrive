// Recorder on the page (#5511, protocol.md › Recorder): record an idea on the phone or iPad, and read what it said once
// a computer has transcribed it. Over the whole screen in the apps' frame (appframe.js), as Studio; the home's
// Recorder card (tilecards.js) opens it.
// - In the iOS app the list's top is the recorder (the app's own, native, so it goes on with the screen locked):
//   Record, then its time and level with Pause / Go on and Save, as the desktop's Recorder. A browser has none.
// - The list: newest first, each with its length, where it is (waiting to send, sent, transcribing) and the
//   transcript's first words. The sidebar picks All or Transcribed.
// - A recording's page, beside the list on an iPad across (af-split), in its place on a phone: its sound to play where this device has it (the app's own, or the computer's WAV) and the
//   transcript, each paragraph's time a tap to play from there; Copy; Delete for the app's own copy.
import { esc, post, toast, ask } from "./api.js";
import { rewrite } from "./keepplace.js";
import { holds } from "./keepselection.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { glyph } from "./glyph.js";
import { linkTrouble } from "./viewhead.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { bridge, data, live, load, one, onRecorder, pending, length, when, STATES, paragraphs } from "./recorderdata.js";
import { returning, until } from "./returnto.js";

const SOON_MS = 5000;           // how often the open view asks again while something is on its way
const LOOK_MS = 30000;          // and otherwise
const FILTERS = [["all", "audio-lines", "All recordings"], ["done", "file-text", "Transcribed"]];
let view = null;                // { el, filter, open: a recording's name or null, item, drawer }
let lastLook = 0;
const audio = new Audio();
audio.preload = "metadata";
let dragging = false;

export function openRecorder() {
  if (view) return;
  history.pushState({ recorder: true }, "");
  const el = document.createElement("div");
  el.className = "detail recorder";
  el.setAttribute("role", "dialog");
  el.innerHTML = frameHtml({ title: "Recorder", label: "Recordings",
    body: `<div class="af-split"><section><div class="af-list rc-body"></div></section>
      <article class="af-pane rc-pane"></article></div>` });
  document.body.append(el);
  enter(el);       // slides in from the right, as every view (viewslide.js)
  view = { el, filter: "all", open: null, item: null, drawer: frame(el.querySelector(".af-app")) };
  el.addEventListener("click", click);
  el.addEventListener("input", seek);
  el.addEventListener("change", () => { dragging = false; });
  edgeSwipe(el, back);
  el.addEventListener("leave", back);     // the top bar's ← (viewbar.js)
  shown = { list: "", pane: "" };
  render();
  load();
}

function back() {
  if (view?.open) return history.state?.rec ? history.back() : closeItem();
  if (history.state?.recorder) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.recorder) return shut();
  if (!history.state.rec && view.open) closeItem();
});

returning("recorder", {
  on: s => !!s.recorder,
  now: () => view && ({ filter: view.filter, open: view.open }),
  async open({ filter, open }) {
    openRecorder();
    view.filter = filter;
    render();
    if (open && await until(() => data.loaded) && view && data.recordings.some(r => r.name === open)) await openItem(open);
  },
});

function shut() {
  if (!view) return;
  leave(view.el);
  view = null;
  audio.pause();
}

function closeItem() {
  view.open = view.item = null;
  audio.pause();
  render();
}

async function openItem(name) {
  history.pushState({ recorder: true, rec: name }, "");
  view.open = name;
  view.item = data.recordings.find(r => r.name === name) || { name };
  render();
  const got = await one(name);
  if (view?.open === name && got) { view.item = got; render(); }
}

// MARK: The recorder (the app's)

function deckHtml() {
  if (!bridge) return "";
  if (live.state === "idle") {
    return `<div class="rc-deck"><button class="pill main rc-big" data-act="start">${glyph("mic")}<span>Record</span></button>
      <span class="rc-hint">It goes on with the screen locked, and goes to your computer to be transcribed.</span></div>`;
  }
  const paused = live.state === "paused";
  return `<div class="rc-deck on${paused ? " paused" : ""}">
    <div class="rc-now"><i class="rc-dot"></i><span class="rc-time">${length(live.seconds)}</span>
      <span class="rc-state">${paused ? "Paused" : "Recording"}</span></div>
    <div class="rc-level"><i style="width:${Math.round((paused ? 0 : live.level) * 100)}%"></i></div>
    <div class="rc-btns"><button class="pill" data-act="${paused ? "resume" : "pause"}">${glyph(paused ? "mic" : "pause")}<span>${paused ? "Go on" : "Pause"}</span></button>
      <button class="pill main" data-act="save">${glyph("square")}<span>Save</span></button></div></div>`;
}

// The time and level follow the recorder without drawing the list again
function tickDeck() {
  if (!view) return;
  const t = view.el.querySelector(".rc-time"), lv = view.el.querySelector(".rc-level i");
  if (t) t.textContent = length(live.seconds);
  if (lv) lv.style.width = `${Math.round((live.state === "paused" ? 0 : live.level) * 100)}%`;
}

// MARK: The list

function sideHtml() {
  const count = f => data.recordings.filter(r => f === "all" || r.state === "done").length;
  return FILTERS.map(([f, g, label]) => `<button class="af-row${view.filter === f ? " on" : ""}" data-filter="${f}">
    ${glyph(g)}<span>${label}</span><b>${count(f) || ""}</b></button>`).join("");
}

function rowsHtml() {
  if (!data.loaded) return `<div class="af-empty">Loading…</div>`;
  if (data.error && !data.recordings.length) return `<div class="af-empty">${esc(data.error)}</div>`;
  const list = data.recordings.filter(r => view.filter === "all" || r.state === "done");
  if (!list.length) {
    return `<div class="af-empty">${view.filter === "done" ? "No transcripts yet." : bridge
      ? "No recordings yet. Record one above: a computer with Recorder transcribes it."
      : "No recordings yet."}</div>`;
  }
  return list.map(r => {
    const where = STATES[r.state] ?? "";
    const sub = [length(r.seconds), where].filter(Boolean).join(" · ");
    return `<div class="af-item rc-row" data-name="${esc(r.name)}">
      <span class="rc-ic ${esc(r.state)}">${glyph(r.state === "done" ? "file-text" : r.state === "waiting" ? "cloud-upload" : r.state === "sent" || r.state === "transcribing" ? "loader" : "audio-lines")}</span>
      <span class="af-t"><b>${esc(r.name)}</b><span>${esc(sub || " ")}</span>${r.snippet ? `<span class="rc-snip">${esc(r.snippet)}</span>` : ""}</span>
      <span class="swhen">${esc(when(r.made))}</span></div>`;
  }).join("");
}

// MARK: A recording's page

function itemHtml(r) {
  const where = STATES[r.state] ?? "";
  const play = !audio.paused && audio.dataset.name === r.name;
  const player = r.audio ? `<div class="rc-player">
    <button class="splay" data-act="play" aria-label="${play ? "Pause" : "Play"}">${glyph(play ? "pause" : "play")}</button>
    <input type="range" class="spos" min="0" max="${Math.max(1, Math.round((r.seconds || 1) * 10))}"
      value="${audio.dataset.name === r.name ? Math.round(audio.currentTime * 10) : 0}" aria-label="Position">
    <span class="stime">${length(audio.dataset.name === r.name ? audio.currentTime : 0)} / ${length(r.seconds)}</span></div>` : "";
  const paras = paragraphs(r.transcript);
  const text = r.transcript === undefined ? `<div class="af-empty">Loading…</div>`
    : paras.length ? `<div class="rc-text">${paras.map(p => `<p>${p.at != null
        ? `<button class="rc-at" data-at="${p.at}"${r.audio ? "" : " disabled"}>${esc(p.mark)}</button>` : ""}${esc(p.text)}</p>`).join("")}</div>`
    : `<div class="af-empty">${esc(where || "No transcript yet.")}${r.state === "recorded" ? " Transcribe it in Recorder on the computer." : ""}</div>`;
  const acts = [r.phone ? `<button class="pill" data-act="delete" aria-label="Delete">${glyph("trash-2")}</button>` : "",
    paras.length ? `<button class="pill main" data-act="copy">${glyph("copy")}<span>Copy</span></button>` : ""].join("");
  const sub = [length(r.seconds), when(r.made)].filter(Boolean).join(" · ");
  return `<div class="rc-head"><button class="af-back rc-back" data-back aria-label="Back to the recordings">${glyph("chevron-left")}</button>
      <div class="who"><b>${esc(r.name)}</b><span>${esc(sub)}</span></div><span class="spacer"></span>${acts}</div>
    <div class="rc-page">${player}${text}</div>`;
}

let shown = { list: "", pane: "" };
function render() {
  if (!view) return;
  const { el } = view;
  const side = sideHtml();
  const rows = el.querySelector(".af-rows");
  if (rows.innerHTML !== side) rewrite(rows, side);
  const list = deckHtml() + `<div class="rc-rows">${rowsHtml()}</div>`;
  if (list !== shown.list) {
    rewrite(el.querySelector(".rc-body"), list);
    shown.list = list;
  }
  for (const row of el.querySelectorAll(".rc-row")) row.classList.toggle("on", row.dataset.name === view.open);
  const pane = view.open ? itemHtml(view.item) : "";
  if (pane !== shown.pane && !dragging && !(shown.open === view.open && holds(el.querySelector(".rc-pane"), render))) {
    // the same recording drawn again (Play, its transcript come) stays where it was read
    const top = shown.open === view.open ? el.querySelector(".rc-page")?.scrollTop || 0 : 0;
    el.querySelector(".rc-pane").innerHTML = pane;
    if (top) el.querySelector(".rc-page").scrollTop = top;
    shown.pane = pane;
    shown.open = view.open;
  }
  el.classList.toggle("reading", !!view.open);
  const n = data.recordings.length;
  setHead(el, view.filter === "done" ? "Transcribed" : "All recordings",
    data.loaded && !data.error ? `${n} recording${n === 1 ? "" : "s"}` : "");
  linkTrouble(el, data.error && `Recorder: ${data.error}`, !!data.error);
}
onRecorder(() => {
  if (!view) return;
  if (view.open) {
    const fresh = data.recordings.find(r => r.name === view.open);
    if (fresh && fresh.state !== view.item.state) openFresh(view.open);
  }
  render();
});
onRecorder(tickDeck);

async function openFresh(name) {
  const got = await one(name);
  if (view?.open === name && got) { view.item = got; render(); }
}

// MARK: Playing

function tick() {
  if (!view || dragging) return;
  const bar = view.el.querySelector(".spos"), time = view.el.querySelector(".stime");
  if (bar) bar.value = Math.round(audio.currentTime * 10);
  if (time && view.item) time.textContent = `${length(audio.currentTime)} / ${length(view.item.seconds)}`;
}
audio.addEventListener("timeupdate", tick);
for (const e of ["play", "pause", "ended"]) audio.addEventListener(e, render);

function playFrom(at) {
  const r = view.item;
  if (!r?.audio) return;
  if (audio.dataset.name !== r.name) {
    audio.dataset.name = r.name;
    audio.src = r.audio;
  }
  if (at != null) audio.currentTime = at;
  audio.play().catch(() => toast("It didn't play", true));
}

function seek(e) {
  if (!e.target.classList.contains("spos")) return;
  dragging = true;
  if (audio.dataset.name !== view.item.name) { audio.dataset.name = view.item.name; audio.src = view.item.audio; }
  audio.currentTime = e.target.value / 10;
}

// MARK: Taps

async function act(what) {
  if (what === "start" || what === "pause" || what === "resume" || what === "save") return bridge?.[what]();
  const r = view.item;
  if (what === "play") return !audio.paused && audio.dataset.name === r.name ? audio.pause() : playFrom(null);
  if (what === "copy") {
    const text = paragraphs(r.transcript).map(p => p.text).join("\n\n");
    try { await navigator.clipboard.writeText(text); toast("Copied"); } catch { toast("It didn't copy", true); }
    return;
  }
  if (what === "delete") {
    const sent = r.state === "done" || r.state === "transcribing";
    if (!await ask("Delete the recording?", sent ? "Its copy on this device goes. The computer keeps its own."
      : "It hasn't reached a computer yet: it goes for good.", "Delete", true)) return;
    try {
      await post("/api/recorder/" + encodeURIComponent(r.name) + "/delete", {});
      back();
      load();
    } catch { /* post's toast said why */ }
  }
}

function click(e) {
  if (!view) return;
  if (e.target.closest(".af-head [data-back], .rc-head [data-back]")) return back();
  if (e.target.closest(".af-menu, .af-scrim")) return;     // the drawer's (appframe.js)
  const nav = e.target.closest(".af-row[data-filter]");
  if (nav) {
    view.filter = nav.dataset.filter;
    view.drawer(false);
    if (view.open) return back();
    return render();
  }
  const a = e.target.closest("[data-act]");
  if (a) return act(a.dataset.act);
  const at = e.target.closest(".rc-at");
  if (at) return playFrom(+at.dataset.at);
  const row = e.target.closest(".rc-row");
  if (row) openItem(row.dataset.name);
}

setInterval(() => {
  if (!view || document.visibilityState !== "visible") return;
  if (Date.now() - lastLook >= (pending() ? SOON_MS : LOOK_MS)) { lastLook = Date.now(); load(); }
}, 1000);
