// The home's Now playing tile (home.js, #4282; filled #4288): low, what Deck plays on the computer, from the state's
// `deck` (#4287, protocol.md › Deck), drawn only when the computer has Deck. The cover, the title, artist · album, a
// playhead, and ⏮ ⏯ ⏭, with ♡ where the tile is wide enough (deck.css).
// Deck writes its state only when more than the position changes, so the page moves the playhead on itself from the
// state's `at`. Nothing playing (Deck stopped, nothing loaded): the last track the page saw, with ▶ alone.
// A tap beside the buttons opens the Deck view (deck.js, #3186), over the whole screen as Notes.
// It plays on the computer, so it dims with the computer off (off.js, off.css), the last track still shown: kept in
// localStorage, as a page opened from the app's copy has no state to take it from.
import { esc, post, store } from "./api.js";
import { put } from "./tile.js";
import { icon } from "./icons.js";
import { openDeck } from "./deck.js";
import { data as queued, loadPlaying, onDeck } from "./deckdata.js";
import { picture, row } from "./tilefaces.js";

const KEEP = "nightdrive.deck";     // localStorage: the last track seen { title, artist, album, cover, duration_ms }
const TICK_MS = 1000;               // the playhead moves this often while playing
const COVER_AGAIN_MS = [3000, 10000, 60000];     // a cover that didn't come is asked for again after these, the last over and over
const HOLD_MS = 4000;               // a pressed ⏯ shows its new state this long before the computer's word on it

let kept = load();
let held = null;                    // { playing, position_ms, at, until }: a pressed ⏯ until the state says it too
let deck = null;                    // the state's deck, as last drawn

function load() {
  try { return JSON.parse(localStorage.getItem(KEEP) || "null"); } catch { return null; }
}

function keep(d) {
  const k = { title: d.title, artist: d.artist, album: d.album, cover: d.cover || null, duration_ms: d.duration_ms };
  if (kept && JSON.stringify(k) === JSON.stringify(kept)) return;
  kept = k;
  try { localStorage.setItem(KEEP, JSON.stringify(k)); } catch { /* private mode, full: only this load has it */ }
}

// What the tile shows: the computer's track, else the last one kept (not playing); null when it never saw one
function shown() {
  const live = store.state?.cached || !store.online ? null : store.state?.deck;
  if (live?.title) {
    keep(live);
    let d = { ...live, last: false };
    if (held && (Date.now() > held.until || held.playing === live.playing)) held = null;
    if (held) d = { ...d, ...held };
    return d;
  }
  held = null;
  return kept ? { ...kept, playing: false, position_ms: null, liked: false, last: true } : null;
}

// The position now: the state's, moved on by the time since it was written while playing
function position(d) {
  if (d.position_ms == null) return null;
  const ms = d.position_ms + (d.playing && d.at ? Math.max(0, Date.now() - d.at) : 0);
  return d.duration_ms ? Math.min(ms, d.duration_ms) : ms;
}

const clock = ms => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

const button = (act, ic, label, cls = "") =>
  `<button class="dk-btn ${cls}" data-act="${act}" aria-label="${label}">${icon(ic, cls.includes("dk-main") ? 22 : 20, 2)}</button>`;

function buttons(d) {
  if (!d) return "";
  if (d.last) return button("toggle", "play", "Play", "dk-main filled");
  return button("previous", "skip-back", "Previous", "filled") +
    button("toggle", d.playing ? "pause" : "play", d.playing ? "Pause" : "Play", "dk-main filled") +
    button("next", "skip-forward", "Next", "filled") +
    button("like", "heart", d.liked ? "Unlike" : "Like", `dk-like${d.liked ? " liked" : ""}`);
}

// In the text the element has, not a new one: WebKit lays that out as no height at first, and the home at its end went
// up by the playhead's line as a second passed (keepplace.js, #5890; the tick is outside the home's own draw)
function words(el, text) {
  if (!el.firstChild) el.textContent = text;
  else if (el.firstChild.data !== text) el.firstChild.data = text;
}

// The playhead: a bar and the time; set straight on its parts each tick, not through put (a tap's :active stays)
function tick(el) {
  const bar = el?.querySelector(".dk-bar");
  if (!bar || !deck) return;
  const at = position(deck);
  const show = at != null && !deck.last && deck.duration_ms > 0;
  bar.hidden = !show;
  if (!show) return;
  bar.querySelector(".dk-fill").style.width = `${(100 * at / deck.duration_ms).toFixed(2)}%`;
  words(bar.querySelector(".dk-now"), clock(at));
  words(bar.querySelector(".dk-len"), clock(deck.duration_ms));
}

async function press(act) {
  const d = deck;
  if (act === "toggle" && d && !d.last) {
    // shown at once: the state follows a second later (deckview.py asks Deck again after a control)
    held = { playing: !d.playing, position_ms: position(d), at: Date.now(), until: Date.now() + HOLD_MS };
    render(document.querySelector('[data-tile="deck"]'));
    // and runs out by itself when no state comes (Deck didn't take it, so nothing changed)
    setTimeout(() => render(document.querySelector('[data-tile="deck"]')), HOLD_MS + 100);
  }
  if (!await post("/api/deck/control", { action: act })) {
    held = null;
    render(document.querySelector('[data-tile="deck"]'));
  }
}

function bind(el) {
  if (el.dataset.bound) return;
  el.dataset.bound = "1";
  el.addEventListener("click", e => {
    const b = e.target.closest(".dk-btn");
    if (b) { e.stopPropagation(); press(b.dataset.act); }
  });
}

let missed = {};         // the cover that didn't come: { cover, times, until }
function coverMissed(id) {
  const times = missed.cover === id ? missed.times + 1 : 1;
  missed = { cover: id, times, until: Date.now() + COVER_AGAIN_MS[Math.min(times, COVER_AGAIN_MS.length) - 1] };
}
function cover(d) {
  if (!d?.cover) return icon("music", 24, 1.8);
  // the app's copy may not reach it with the computer off, nor a computer just started its network: the note's icon until
  // it is asked for again (onerror can't be inline under the CSP)
  const again = missed.cover === d.cover ? missed.times : 0;
  if (again && Date.now() < missed.until) return icon("music", 24, 1.8);
  return `<img class="dk-cover" alt="" src="/api/deck/cover?v=${encodeURIComponent(d.cover)}${again ? `&again=${again}` : ""}">`;
}

function render(el) {
  if (!el) return;
  bind(el);
  deck = shown();
  el.classList.toggle("playing", !!deck?.playing);
  put(el, ".tile-ic", cover(deck));
  const img = el.querySelector(".dk-cover");
  if (img && !img.onerror) {
    const id = deck.cover;
    img.onerror = () => { coverMissed(id); if (img.isConnected) render(el); };
  }
  put(el, ".tile-name", esc(deck?.title || "Now playing"));
  // one line cut at its end: artist · album, the album giving way first
  const by = [deck?.last && "Last played", deck?.artist, deck?.album].filter(Boolean).map(esc).join(" · ");
  put(el, ".tile-state", deck ? `<span class="dk-by">${by}</span>` : store.state?.deck ? "<span>Nothing playing</span>" : "");
  put(el, ".dk-btns", buttons(deck));
  tick(el);
}

// Its largest size has what comes next too (#5960), which the state leaves out and nothing tells of: asked for as long as
// the tile is that large, soon when the answer is another track's or none came, else now and then. The rest of its sizes
// are deck.css's, of the same parts
const NEXT_SOON_MS = 4000, NEXT_MS = 30000;
let nextAsked = -Infinity;
function askNext() {
  if (!deck || deck.last) return;
  const p = queued.playing, right = p?.title === deck.title && p?.album === deck.album;
  if (performance.now() - nextAsked < (right ? NEXT_MS : NEXT_SOON_MS)) return;
  nextAsked = performance.now();
  loadPlaying();
}
function upNext(at) {
  if (at < 4 || !deck || deck.last) return "";
  askNext();
  // (the answer from before a skip may still have what plays now)
  const next = (queued.playing?.queue || []).filter(t => t.title !== deck.title || t.artist !== deck.artist).slice(0, 2);
  return next.length ? `<div class="tf-sec">Up next</div>${next.map(t => row(
    picture(t.album_uri && `/api/deck/art?uri=${encodeURIComponent(t.album_uri)}`, "music"),
    t.title, t.artist, t.duration_ms ? clock(t.duration_ms) : "")).join("")}` : "";
}

export const deckTile = {
  id: "deck", name: "Now playing", size: "low", plugin: "deck", computer: true, app: "deck", open: openDeck, on: [onDeck], face: upNext,
  html: () => `<span class="tile-ic"></span>
    <div class="tile-text"><div class="tile-name"></div><div class="tile-state"></div></div>
    <div class="dk-bar" hidden><span class="dk-now"></span><span class="dk-track"><i class="dk-fill"></i></span><span class="dk-len"></span></div>
    <div class="dk-btns"></div>`,
  render,
};

setInterval(() => {
  if (document.visibilityState !== "visible") return;
  const el = document.querySelector('[data-tile="deck"]');
  if (el && missed.until && missed.cover === deck?.cover && Date.now() >= missed.until && !el.querySelector(".dk-cover")) render(el);
  if (deck?.playing) tick(el);
  if (el?.dataset.at === "4" && el.offsetParent) askNext();
}, TICK_MS);
