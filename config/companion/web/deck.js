// Deck on the page (#3186, protocol.md › Deck): the desktop's Deck window for the music the computer plays. Over the
// whole screen, as Notes: its sections in a sidebar as the window's (Now playing, Shelf, Curated, Radio, Search, Queue,
// History), the page picked beside them, an artist or an album opened over it with ← back, and the player's bar under
// them (deckplayer.js). On a phone the sections are a row of chips over the page. The home's Now playing tile opens it.
// It all plays on the computer, through its speaker: with the computer off the view is dimmed with a note, as the tile.
// The view and each page opened in it are steps in the browser's history, so Back and the edge swipe go back one.
import { esc, store, subscribe, toast } from "./api.js";
import { data, follow, loadLibrary, loadPlaying, loadSpeakers, onDeck, send, spotify } from "./deckdata.js";
import { albums, heading, PAGES } from "./deckrows.js";
import { barHtml, bindInputs, busy, nowPage, playerClick, speakersSheet, tick } from "./deckplayer.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { onOff } from "./off.js";
import { edgeSwipe } from "./swipe.js";

const SECTIONS = [
  { id: "now", name: "Now playing", glyph: "audio-lines" },
  { id: "shelf", name: "Shelf", glyph: "library" },
  { id: "curated", name: "Curated", glyph: "sparkles" },
  { id: "radio", name: "Radio", glyph: "radio" },
  { id: "search", name: "Search", glyph: "search" },
  { id: "queue", name: "Queue", glyph: "list-music" },
  { id: "history", name: "History", glyph: "history" },
];
const TICK_MS = 1000;
const SPEAKERS_MS = 15000;      // the speakers asked again this often while open (one may be picked on the desktop)
let view = null;                // { el, stack: [page…], sheet, query }: a page is { kind, … }
let shown = { rows: "", bar: "", side: "", head: "" };

const top = () => view.stack.at(-1);

export function openDeck() {
  if (view) return;
  history.pushState({ deck: 1 }, "");
  const el = document.createElement("div");
  el.className = "detail deck";
  el.setAttribute("role", "dialog");
  el.innerHTML = `<header class="dhead"><div class="who"><b>Deck</b><span class="dk-sub">Plays on the computer</span></div>
      <span class="spacer"></span><button class="close" aria-label="Close">${icon("x", 18)}</button></header>
    <div class="dk-box"><nav class="dk-side" aria-label="Sections"></nav>
      <section class="dv-page"><div class="dk-phead"></div><div class="dk-rows"></div></section></div>
    <footer class="dv-player"></footer><div class="dk-offnote"></div>`;
  document.body.append(el);
  view = { el, stack: [{ kind: "now" }], sheet: false, query: "" };
  el.addEventListener("click", click);
  el.addEventListener("submit", e => { e.preventDefault(); find(e.target.querySelector("input").value); });
  // a cover that didn't load (none, the computer gone): the music glyph's box in its place (no inline onerror: CSP)
  el.addEventListener("error", e => {
    if (e.target.tagName === "IMG") { e.target.parentElement?.classList.add("none"); e.target.remove(); }
  }, true);
  bindInputs(el);
  edgeSwipe(el, back);
  shown = { rows: "", bar: "", side: "", head: "" };
  offline(document.body.classList.contains("machine-off"));
  render();
  loadLibrary();
  loadPlaying();
  loadSpeakers();
}

function shut() {
  view?.el.remove();
  view = null;
}

// ← in the page, the edge swipe and Back: one step, then the view closes
function back() {
  if (history.state?.deck) history.back(); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.deck) return shut();
  const depth = history.state.deck;
  if (view.sheet) { view.sheet = false; }
  while (view.stack.length > depth) view.stack.pop();
  render(true);
});
if (history.state?.deck) history.replaceState(null, "");    // a reload opens the page, not the view

function pick(id) {
  // a section's own page: the steps opened in the one before are let go of
  const steps = view.stack.length - 1;
  view.stack = [{ kind: id }];
  if (steps > 0) history.go(-steps);
  render(true);
  if (id === "search") view.el.querySelector(".dk-find input")?.focus();
  if (id === "queue" || id === "now") loadPlaying();
}

function push(page) {
  view.stack.push(page);
  history.pushState({ deck: view.stack.length }, "");
  render(true);
}

async function openAlbum(uri) {
  const page = { kind: "album", uri, album: albums.get(uri) || null, tracks: null };
  push(page);
  try {
    const got = await spotify("album", uri);
    page.album = { ...got.album, ...albums.get(uri) };
    page.tracks = got.tracks || [];
  } catch (e) { page.error = e.message; }
  render();
}

async function openArtist(id, name, shelf) {
  const page = { kind: "artist", id, name, shelf, albums: null };
  push(page);
  if (shelf) return;
  try { page.albums = await spotify("artist", id); } catch (e) { page.error = e.message; }
  render();
}

async function find(q) {
  const page = top();
  view.query = q.trim();
  if (view.query.length < 2) return;
  page.busy = true; page.error = ""; render();
  try { page.results = await spotify("search", view.query); } catch (e) { page.error = e.message; }
  page.busy = false;
  render();
}

// MARK: Drawing

function sideHtml() {
  const on = view.stack[0].kind;
  return SECTIONS.map(s => `<button class="dk-nav${s.id === on ? " on" : ""}" data-section="${s.id}">${glyph(s.glyph)}<span>${s.name}</span>
    ${s.id === "queue" && data.playing?.queue?.length ? `<em>${data.playing.queue.length}</em>` : ""}</button>`).join("");
}

function pageHead(p) {
  const [title, sub] = p.kind === "now" ? ["Now playing", ""] : heading(p);
  const backBtn = view.stack.length > 1 ? `<button class="dk-back" data-back aria-label="Back">${icon("chevron-left", 22)}</button>` : "";
  const shelfSwitch = p.kind === "shelf" ? `<div class="dk-switch"><button data-shelf-by="artists" class="${p.albums ? "" : "on"}">Artists</button>
    <button data-shelf-by="albums" class="${p.albums ? "on" : ""}">Albums</button></div>` : "";
  const findBox = p.kind === "search" ? `<form class="dk-find"><input type="search" enterkeyhint="search" placeholder="Artists, albums and songs"
    aria-label="Search Spotify" autocomplete="off" value="${esc(view.query)}"><button class="pill" type="submit">${glyph("search")}</button></form>` : "";
  return `<div class="dk-title">${backBtn}<div class="who"><b>${esc(title)}</b>${sub ? `<span>${esc(sub)}</span>` : ""}</div>${shelfSwitch}</div>${findBox}`;
}

function render(scrollTop = false) {
  if (!view) return;
  const { el } = view, p = top();
  const side = sideHtml();
  if (side !== shown.side) {
    el.querySelector(".dk-side").innerHTML = side;
    // a phone's row of chips: the picked one in sight
    el.querySelector(".dk-nav.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  const head = pageHead(p);
  const ph = el.querySelector(".dk-phead");
  // the search field keeps its text and focus: drawn again only when the page changes
  const key = String(view.stack.length) + p.kind;
  if (ph.dataset.page !== key || p.kind !== "search" && shown.head !== head) {
    ph.innerHTML = head;
    ph.dataset.page = key;
  }
  const rows = p.kind === "now" ? nowPage() : PAGES[p.kind](p);
  const box = el.querySelector(".dk-rows");
  if (rows !== shown.rows && !busy()) box.innerHTML = rows;
  if (scrollTop) box.scrollTop = 0;
  const bar = p.kind === "now" ? "" : barHtml();
  if (bar !== shown.bar) el.querySelector(".dv-player").innerHTML = bar;
  el.classList.toggle("at-now", p.kind === "now");
  el.querySelector(".dk-sheetbox")?.remove();
  if (view.sheet) el.insertAdjacentHTML("beforeend", `<div class="dk-sheetbox scrim">${speakersSheet()}</div>`);
  shown = { rows, bar, side, head };
}

function offline(on) {
  if (!view) return;
  view.el.classList.toggle("off", on);
  view.el.querySelector(".dk-offnote").textContent = on ? `${store.state?.host || "The computer"} isn't on: Deck plays there` : "";
}

// MARK: Taps

function click(e) {
  if (!view) return;
  const t = e.target;
  if (t.closest(".dhead .close")) return view.stack.length > 1 ? history.go(-view.stack.length) : back();
  if (t.closest("[data-back]")) return back();
  if (t.closest("[data-sheet-close]") || t.classList.contains("dk-sheetbox")) { view.sheet = false; return render(); }
  if (t.closest("[data-speakers]")) { view.sheet = true; loadSpeakers(); return render(); }
  if (playerClick(e, render)) return;
  const q = s => t.closest(s);
  let b;
  if ((b = q("[data-section]"))) return pick(b.dataset.section);
  if ((b = q("[data-page]"))) return pick(b.dataset.page);
  if ((b = q("[data-shelf-by]"))) { top().albums = b.dataset.shelfBy === "albums"; return render(true); }
  if ((b = q("[data-play-album]"))) return send("play", { album: b.dataset.playAlbum });
  if ((b = q("[data-queue-album]"))) return send("queue", { album: b.dataset.queueAlbum }).then(ok => ok && note("Added to the queue"));
  if ((b = q("[data-play-track]"))) return send("play", { track: b.dataset.playTrack, album: b.dataset.of });
  if ((b = q("[data-queue-track]"))) return send("queue", { track: b.dataset.queueTrack, album: b.dataset.of }).then(ok => ok && note("Added to the queue"));
  if ((b = q("[data-unqueue]"))) return send("unqueue", { index: +b.dataset.unqueue });
  if ((b = q("[data-clear]"))) return send("clear", {});
  if ((b = q("[data-radio]"))) return send("play", { genre: b.dataset.radio });
  if ((b = q("[data-artist]"))) return openArtist(b.dataset.artist, b.dataset.name, !!b.dataset.shelf || !b.dataset.artist);
  if ((b = q("[data-album]")) && b.dataset.album) return openAlbum(b.dataset.album);
}

const note = text => toast(text);

onDeck(() => render());
subscribe(() => { follow(() => !!view); render(); });
onOff(on => offline(on));
setInterval(() => {
  if (!view || document.visibilityState !== "visible") return;
  if (store.state?.deck?.playing) tick(view.el);
}, TICK_MS);
setInterval(() => { if (view && document.visibilityState === "visible") loadSpeakers(); }, SPEAKERS_MS);
