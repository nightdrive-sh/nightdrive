// Deck on the page (#3186, protocol.md › Deck): the desktop's Deck window for the music the computer plays. Over the
// whole screen, as Notes: its sections in a sidebar as the window's (Now playing, Shelf, Curated, Radio, Search, Queue,
// History), the page picked beside them, an artist or an album opened over it, and the player's bar under them
// (deckplayer.js). The sidebar, the head (← one step back or out, the page's name) and the drawer on a phone are the
// apps' frame, as Tasks' (appframe.js, #4367). The home's Now playing tile opens it.
// It all plays on the computer, through its speaker: with the computer off the view is dimmed, as the tile, with no
// words over it (#4391): the tile's tap says it then, and the pill's red dot.
// The view and each page opened in it are steps in the browser's history, so Back and the edge swipe go back one.
import { esc, store, subscribe, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { data, follow, loadLibrary, loadPlaying, loadSpeakers, onDeck, send, spotify } from "./deckdata.js";
import { albums, heading, PAGES } from "./deckrows.js";
import { barHtml, bindInputs, busy, nowPage, playerClick, speakersSheet, tick } from "./deckplayer.js";
import { glyph } from "./glyph.js";
import { searchHtml, wireSearch } from "./floatsearch.js";
import { frame, frameHtml, setHead } from "./appframe.js";
import { onOff } from "./off.js";
import { edgeSwipe } from "./swipe.js";
import { enter, leave } from "./viewslide.js";
import { dropPages, popPage, pushPage } from "./pageslide.js";
import { returning } from "./returnto.js";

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
let view = null;                // { el, stack: [page…], sheet, query, drawer: open(on) }: a page is { kind, … }
const NARROW_PX = 720;          // as Tasks': under this the sections are a drawer
let shown = { rows: "", bar: "", side: "", head: {} };

const top = () => view.stack.at(-1);

export function openDeck() {
  if (view) return;
  history.pushState({ deck: 1 }, "");
  const el = document.createElement("div");
  el.className = "detail deck";
  el.setAttribute("role", "dialog");
  // The apps' frame (appframe.js, #4367): the sections in the sidebar (a drawer on a phone), the head with ← (a step
  // back, or out) and the page's name, the page's rows under it; the player's bar under them all
  el.innerHTML = frameHtml({
    title: "Deck", label: "Sections", actions: `<div class="dk-acts"></div>`,
    body: `<div class="dk-findbox"></div><div class="af-list dk-rows"></div>`,
  }) + `<footer class="dv-player"></footer>`;
  document.body.append(el);
  enter(el);       // slides in from the right, as an iPhone app's page (viewslide.js, #5480)
  view = { el, stack: [{ kind: "now" }], sheet: false, query: "",
           drawer: frame(el.querySelector(".af-app"), { narrowPx: NARROW_PX, list: el.querySelector(".dk-rows") }) };
  el.querySelector(".af-main").classList.add("af-float");    // Search's field floats at its foot (floatsearch.css)
  el.addEventListener("click", click);
  wireSearch(el, { find });     // Spotify's search is asked on Enter or the magnifier only, not as you type
  // a cover that didn't load (none, the computer gone): the music glyph's box in its place (no inline onerror: CSP)
  el.addEventListener("error", e => {
    if (e.target.tagName === "IMG") { e.target.parentElement?.classList.add("none"); e.target.remove(); }
  }, true);
  bindInputs(el);
  edgeSwipe(el, back);
  el.addEventListener("leave", out);     // the top bar's ← (viewbar.js, #4984)
  shown = { rows: "", bar: "", side: "", head: {} };
  offline(document.body.classList.contains("machine-off"));
  render();
  loadLibrary();
  loadPlaying();
  loadSpeakers();
}

function shut() {
  leave(view?.el);
  view = null;
}

// ← in the page, the edge swipe and Back: one step, then the view closes
function back() {
  if (history.state?.deck) history.back(); else shut();
}
// Out of the view whatever page it is on (the top bar's ←): all its steps at once
function out() {
  const steps = history.state?.deck;
  if (steps) history.go(-steps); else shut();
}
addEventListener("popstate", () => {
  if (!view) return;
  if (!history.state?.deck) return shut();
  const depth = history.state.deck;
  if (view.sheet) { view.sheet = false; }
  // one step back slides the page off as an iPhone app's (pageslide.js, #5480); more at once (the top bar's ←) at once
  const main = view.el.querySelector(".af-main"), steps = view.stack.length - depth;
  const apply = () => { while (view.stack.length > depth) view.stack.pop(); render(true); };
  if (steps === 1) popPage(main, apply);
  else { if (steps > 1) dropPages(main); apply(); }
});

// Over the page's own Reload (returnto.js): the section and what is open over it. query: Search's, asked again
returning("deck", {
  on: s => !!s.deck,
  now: () => view && ({ query: view.query, stack: view.stack.map(({ kind, albums, uri, album, id, name, shelf }) =>
    ({ kind, uri, album, id, name, shelf, by: albums === true })) }),
  open({ query, stack: [first, ...over] }) {
    openDeck();
    if (SECTIONS.some(s => s.id === first.kind)) view.stack = [{ kind: first.kind, albums: first.by }];
    if (first.kind === "search") view.query = query;
    render(true);
    if (first.kind === "search" && query) find(query);
    for (const p of over) p.kind === "album" ? openAlbum(p.uri, p.album) : openArtist(p.id, p.name, p.shelf);
  },
});

function pick(id) {
  // a section's own page: the steps opened in the one before are let go of
  const steps = view.stack.length - 1;
  dropPages(view.el.querySelector(".af-main"));
  view.stack = [{ kind: id }];
  view.drawer(false);
  if (steps > 0) history.go(-steps);
  render(true);
  if (id === "search") view.el.querySelector(".af-find input")?.focus();
  if (id === "queue" || id === "now") loadPlaying();
}

// An album or an artist slides in over the page before it, as an iPhone app's page (pageslide.js, #5480)
function push(page) {
  pushPage(view.el.querySelector(".af-main"), () => {
    view.stack.push(page);
    history.pushState({ deck: view.stack.length }, "");
    render(true);
  });
}

// was: what is known of it already, over a reload, when the library hasn't come yet
async function openAlbum(uri, was = null) {
  const page = { kind: "album", uri, album: albums.get(uri) || was, tracks: null };
  push(page);
  try {
    const got = await spotify("album", uri);
    page.album = { ...got.album, ...(albums.get(uri) || was) };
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
  const words = view.query = q.trim();
  // emptied (its × or Escape): the page as it opened, not the last words' results under an empty field
  if (!words) { page.results = null; page.error = ""; page.busy = false; return render(); }
  if (words.length < 2) return;
  page.busy = true; page.error = ""; render();
  let got = null, error = "";
  try { got = await spotify("search", words); } catch (e) { error = e.message; }
  if (view?.query !== words) return;       // emptied or searched again meanwhile: those words' answer is the one shown
  page.results = got; page.error = error;
  page.busy = false;
  render();
}

// MARK: Drawing

function sideHtml() {
  const on = view.stack[0].kind;
  return SECTIONS.map(s => `<button class="af-row${s.id === on ? " on" : ""}" data-section="${s.id}">${glyph(s.glyph)}<span>${s.name}</span>
    <b>${s.id === "queue" && data.playing?.queue?.length ? data.playing.queue.length : ""}</b></button>`).join("");
}

// The head's name and the line under it, the actions at its end (the shelf's Artists | Albums, then Pick for me on
// every page, as the desktop window's title bar: from Curated on Curated, from the shelf on the shelf, else either),
// and Search's field under it
function pageHead(p) {
  const [title, sub] = p.kind === "now" ? ["Now playing", "Plays on the computer"] : heading(p);
  const from = p.kind === "curated" || p.kind === "shelf" ? p.kind : "any";
  const acts = (p.kind === "shelf" ? `<div class="dk-switch"><button data-shelf-by="artists" class="${p.albums ? "" : "on"}">Artists</button>
    <button data-shelf-by="albums" class="${p.albums ? "on" : ""}">Albums</button></div>` : "")
    + `<button class="pill main af-add" data-pick="${from}" aria-label="Pick for me">${glyph("dices")}<span>Pick for me</span></button>`;
  const find = p.kind === "search" ? searchHtml({ placeholder: "Artists, albums and songs", label: "Search Spotify", value: view.query }) : "";
  return { title, sub, acts, find };
}

function render(scrollTop = false) {
  if (!view) return;
  const { el } = view, p = top();
  const side = sideHtml();
  if (side !== shown.side) {
    rewrite(el.querySelector(".af-rows"), side);
  }
  const head = pageHead(p);
  setHead(el, esc(head.title), esc(head.sub || ""));
  if (head.acts !== shown.head.acts) el.querySelector(".dk-acts").innerHTML = head.acts;
  // the search field keeps its text and focus: drawn again only when the page changes. Its mark is data-drawn, not
  // data-page: a tap inside the field's box (its button, the click Enter makes on it) would be taken as a section's
  // link (click's [data-page]) and open a page with no rows, named Shelf (#4983)
  const fb = el.querySelector(".dk-findbox");
  const key = String(view.stack.length) + p.kind;
  if (fb.dataset.drawn !== key) { fb.innerHTML = head.find; fb.dataset.drawn = key; }
  const rows = p.kind === "now" ? nowPage() : PAGES[p.kind](p);
  const box = el.querySelector(".dk-rows");
  if (rows !== shown.rows && !busy()) rewrite(box, rows);
  if (scrollTop) box.scrollTop = 0;
  const bar = p.kind === "now" ? "" : barHtml();
  if (bar !== shown.bar) el.querySelector(".dv-player").innerHTML = bar;
  el.classList.toggle("at-now", p.kind === "now");
  // its own ← shows beside the top bar's only where it is a step back, not out (viewbar.css)
  el.querySelector(".af-app").classList.toggle("deep", view.stack.length > 1);
  el.querySelector(".dk-sheetbox")?.remove();
  if (view.sheet) el.insertAdjacentHTML("beforeend", `<div class="dk-sheetbox scrim">${speakersSheet()}</div>`);
  shown = { rows, bar, side, head };
}

function offline(on) {
  if (!view) return;
  view.el.classList.toggle("off", on);
}

// MARK: Taps

function click(e) {
  if (!view) return;
  const t = e.target;
  if (t.closest("[data-back]")) return back();
  if (t.closest(".af-menu, .af-scrim")) return;     // the drawer's (appframe.js)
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
  if ((b = q("[data-jump]"))) return send("jump", { index: +b.dataset.jump, track: b.dataset.track }).then(ok => ok || loadPlaying());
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
