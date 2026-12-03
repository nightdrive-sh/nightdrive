// The Deck view's data (deck.js, #3186; protocol.md › Deck): Deck's library (the shelf, Curated, the history, the genre
// radios), what plays with its queue, the speakers, and Spotify's albums, artists and searches, each asked of the
// computer (lib/decklib.py). Spotify's answers are kept for the page's life: each one is a request that counts toward
// Spotify's limit, so nothing is asked twice and a search goes only when asked for.
import { esc, store, toast } from "./api.js";

export const data = { library: null, playing: null, speakers: null, error: "" };
const kept = new Map();           // "album:URI", "artist:ID", "search:Q" → its answer
const listeners = [];
export function onDeck(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(); };

async function ask(path) {
  const r = await fetch(path);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `It didn't work (${r.status})`);
  return j;
}

export async function loadLibrary() {
  try { data.library = await ask("/api/deck/library"); data.error = ""; } catch (e) { data.error = e.message; }
  changed();
}

// What plays: the queue's URIs and the radio, which the state's `deck` leaves out; asked again when that changes
let playingAsk = null;
export function loadPlaying() {
  playingAsk ??= ask("/api/deck/playing").then(p => { data.playing = p; changed(); })
    .catch(() => {}).finally(() => { playingAsk = null; });
  return playingAsk;
}

export async function loadSpeakers() {
  try { data.speakers = await ask("/api/deck/speakers"); } catch (e) { data.speakers = { error: e.message }; }
  changed();
}

// An album with its tracks, an artist's albums, a search: kept (a failure isn't, so a later look tries again)
export async function spotify(kind, key) {
  const id = `${kind}:${key}`;
  if (kept.has(id)) return kept.get(id);
  const q = kind === "album" ? `album?uri=${encodeURIComponent(key)}` : kind === "artist"
    ? `artist?id=${encodeURIComponent(key)}` : `search?q=${encodeURIComponent(key)}`;
  const got = await ask(`/api/deck/${q}`);
  kept.set(id, got);
  return got;
}

// A POST whose answer matters (the speakers', the new queue); false with a toast when it failed
export async function send(what, body) {
  try {
    const r = await fetch(`/api/deck/${what}`, { method: "POST", body: JSON.stringify(body),
      headers: { "Content-Type": "application/json", "X-Companion": "1" } });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { toast(j.error || `It didn't work (${r.status})`, true); return false; }
    if (j.playing) data.playing = j.playing;
    if (j.outputs) data.speakers = j;
    changed();
    return j;
  } catch {
    toast("No connection to the computer", true);
    return false;
  }
}

// A cover by URI (the server fetches it: the page's CSP takes images from itself alone); the music glyph until it
// loads, and in its place when there is none (deck.js swaps it on error)
export function art(uri, cls = "dk-art") {
  return uri ? `<span class="${cls}"><img alt="" loading="lazy" src="/api/deck/art?uri=${encodeURIComponent(uri)}"></span>`
    : `<span class="${cls} none"></span>`;
}

export const clock = ms => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

// The state's deck changed (a track, play or pause, a like): what plays is asked again while the view is open
let lastDeck = "";
export function follow(open) {
  const d = store.state?.deck;
  const key = d ? `${d.title}|${d.album}|${d.playing}|${d.at}` : "";
  if (open() && key !== lastDeck) { lastDeck = key; loadPlaying(); }
}

export { esc };
