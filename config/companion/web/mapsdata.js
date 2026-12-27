// The user's own places in the Maps view (#6020, protocol.md › Maps): Home, Work and Favourites, the desktop's list, read and changed
// through the computer (/api/maps), whose Hub sync takes a change on to the others. The page keeps the last list and the
// changes the computer hasn't had, so the places open and can be changed with it off: a change shows at once, waits in the queue
// and goes when the computer answers. Shown is always the computer's list with the queue done on it, so an undo of one
// that waits is only taking it out.
// With the list come Maps' settings that hold here too: { power, plug, car (its plug), imperial }.
// And the routes saved there (routes: lib/routestore.py's), saved and removed by mapsroutes.js.
// Recents, the places looked up last, are the device's own, as they are each computer's.
import { store, subscribe, timeout, toast } from "./api.js";
import { keyOf } from "./mapskey.js";

const KEEP = "nightdrive.maps", RECENTS = "nightdrive.maps.recents", DONE = "nightdrive.maps.done";
const RECENT = 20;
const TRIES = 5;             // a change the computer fails at this many times is dropped, and said
const GET_MS = 45000, POST_MS = 60000;       // a connection that hangs gives up; the computer's own limit is 40 s
const AGAIN_MS = 10000;      // a list that didn't come, or a change that didn't go, is tried again
const NAMES = { home: "Home", work: "Work" };
const GLYPHS = { home: "house", work: "briefcase" };

const read = (key, none) => { try { return JSON.parse(localStorage.getItem(key)) ?? none; } catch { return none; } };
// → whether it is kept: not in a private window, nor a full store, where it only shows
const write = (key, value) => {
  try {
    const text = JSON.stringify(value);
    if (localStorage.getItem(key) !== text) localStorage.setItem(key, text);
    return true;
  } catch { return false; }
};

const old = read(KEEP, {});
let base = old.places || [], queue = old.queue || [], loaded = !!old.places;
export const data = { settings: old.settings || null, routes: old.routes || [], places: [], loaded, waiting: 0, recents: read(RECENTS, []) };
const listeners = [];
export function onMaps(fn) { listeners.push(fn); }
const tell = () => { for (const fn of listeners) fn(); };

// MARK: A change, as the desktop's favourites.py does it

export const same = (a, b) => a.id || b.id ? a.id === b.id : a.lat.toFixed(5) === b.lat.toFixed(5) && a.lng.toFixed(5) === b.lng.toFixed(5);
const usual = (which, p) => ({ id: "", name: NAMES[which], kind: "", glyph: GLYPHS[which], lat: p.lat, lng: p.lng, address: [p.address], full: [p.address],
  brief: p.address, cc: "", zoom: 16, box: null, note: "", saved: false, place: NAMES[which], which, words: [which], key: `place:${NAMES[which]}` });

function apply(list, { do: what, body }) {
  if (what === "save") {
    const { was, whole, ...given } = body, key = given.key || keyOf(given), there = list.find(p => p.key === key);
    if (!there && !whole && given.lat === undefined) return list;
    return [...list.filter(p => p !== there), { note: "", place: "", which: "", words: [], ...(there || whole), ...given, key, saved: true }];
  }
  if (what === "remove") {
    // One that is a Location too stays as that
    return list.flatMap(p => p.key !== body.key ? [p] : p.place ? [{ ...p, saved: false, key: `place:${p.place}` }] : []);
  }
  if (what === "address") {
    const there = list.find(p => p.which === body.which);
    return [...list.filter(p => p !== there), { ...usual(body.which, body), ...(there && { name: there.name, place: there.place, key: there.key, words: there.words }) }];
  }
  if (what === "noaddress") return list.filter(p => p.which !== body.which);
  return list;             // back: only the computer knows what to
}
const first = p => ["home", "work"].includes(p.which) ? (p.which === "home" ? 0 : 1) : 2;
const by = (a, b) => a < b ? -1 : a > b ? 1 : 0;
function redo(keep = true) {
  together();
  // The user's own order, once they have one on the computer (favorder.py): a new one is last there. Until then by name
  const mine = base.some(p => p.order >= 0), order = p => mine ? p.order ?? base.length : 0;
  data.places = queue.filter(op => !op.undone).reduce(apply, base)
    .sort((a, b) => first(a) - first(b) || order(a) - order(b) || by(a.name.toLowerCase(), b.name.toLowerCase()) || by(a.key, b.key));
  data.loaded = loaded;
  data.waiting = queue.length;
  if (keep) put();
  tell();
}
const put = () => { if (write(KEEP, { places: loaded ? base : undefined, queue, settings: data.settings || undefined, routes: data.routes })) for (const op of queue) stored.add(op.id); };
// Another window of the page has the same store: what it queued is taken along, and what it saw through is let go. Both may
// send one: the computer knows it by its id, and does it once
const stored = new Set(), over = new Set();       // ids: written to the store; seen through here, or dropped
function together() {
  const there = read(KEEP, {}).queue || [], ids = new Set(there.map(op => op.id));
  for (const op of there) {
    const mine = queue.find(o => o.id === op.id);
    if (mine && op.undone) mine.undone = true;
    if (mine && op.unsure) mine.unsure = true;
    stored.add(op.id);
  }
  queue = [...queue.filter(op => op === sending || ids.has(op.id) || !stored.has(op.id)),
           ...there.filter(op => !over.has(op.id) && !queue.some(o => o.id === op.id))];
}
addEventListener("storage", e => { if (e.key === KEEP) redo(false); });       // not written back: the two would answer each other for ever
const drop = op => { over.add(op.id); queue = queue.filter(o => o.id !== op.id); };

// MARK: The computer

let later = 0;                          // the next try, while the computer is on but didn't answer
let sending = null, busy = false;       // the change on its way; the queue being seen to
let turn = 0;                           // counts the changes and their answers: a list asked for before one is older than it
const answers = new Map();              // a change's id → the computer's answer, for its undo; the last ones kept for the other windows
function answered(op, { places, ...answer }) {
  answers.set(op.id, answer);
  write(DONE, [...read(DONE, []), [op.id, answer]].slice(-10));
}
const answerOf = id => answers.get(id) || read(DONE, []).find(([i]) => i === id)?.[1];
const heads = { "Content-Type": "application/json", "X-Companion": "1" };
redo();

async function flush() {
  if (busy) return;
  busy = true;
  try { while (queue.length && await send(queue[0])); } finally { busy = false; }
  clearTimeout(later);
  later = 0;
  if (queue.length && store.online) later = setTimeout(load, AGAIN_MS);
}
// → whether it is over: done, or refused
async function send(op) {
  let r = null, answer = {};
  const before = !!op.unsure;
  sending = op;
  op.unsure = true;            // from here on it may be done; written down first, for another window and a reload
  put();
  try {
    r = await fetch(`/api/maps/${op.do}`, { method: "POST", headers: heads, body: JSON.stringify({ ...op.body, op: op.id }), signal: timeout(POST_MS) });
    answer = await r.json();
  } catch { /* no connection, or it went before the whole answer: it waits */ }
  sending = null;
  turn++;
  if (r?.ok && Array.isArray(answer.places)) {
    base = answer.places;
    loaded = true;
    drop(op);
    answered(op, answer);
    redo();
    if (op.undone) revert(op, answer, { next: true });         // before what was changed since: that stays the last word
    return true;
  }
  const refused = [400, 409, 413].includes(r?.status);        // 409: the recorded demo's, to any change
  if (r?.status === 502) op.tries = (op.tries || 0) + 1;
  if (refused || op.tries >= TRIES) {
    toast(answer.error || "It didn't work", true);
    drop(op);
    redo();
    return true;
  }
  if (r?.status === 503 && !before) { op.unsure = false; put(); }        // the app's own, for a computer that is off: it never got there
  redo();
  return false;
}

// The computer's list, after what waits has gone. Asked for while one is being fetched, it is fetched once more
let asking = false, more = false;
export async function load() {
  if (asking) { more = true; return; }
  asking = true;
  clearTimeout(later);
  later = 0;
  let got = null;
  do {
    more = false;
    await flush();
    if (queue.length) break;
    const from = turn;
    try {
      const r = await fetch("/api/maps", { signal: timeout(GET_MS) });
      got = r.ok ? await r.json() : null;
    } catch { got = null; /* off: the kept list shows */ }
    if (from !== turn || queue.length) { more = true; continue; }           // changed here meanwhile: that list is the old one
    if (Array.isArray(got?.places)) { base = got.places; loaded = true; data.settings = got.settings || data.settings; data.routes = got.routes || data.routes; redo(); }
  } while (more);
  asking = false;
  if (!Array.isArray(got?.places) && store.online) later = setTimeout(load, AGAIN_MS);
}

// The saved routes as the computer answered to a change of them; a list asked for before that is older
export function setRoutes(list) {
  data.routes = list;
  turn++;
  put();
  tell();
}

let seen = "", was = false;
subscribe(state => {
  if (!store.online || state?.cached || !(state?.plugins || []).includes("maps")) { was = false; return; }
  if (was && seen === state.maps) { if (queue.length && !later) flush(); return; }
  was = true;
  seen = state.maps;
  load();
});

// Does a change: at once here, on the computer when it answers. → undo(). place: what a removal takes, should the computer not say;
// next: before those that wait
function change(what, body, { place, next = false } = {}) {
  const op = { id: [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, "0")).join(""), do: what, body, place };
  if (next) queue.unshift(op); else queue.push(op);
  turn++;
  redo();
  flush();
  return function undo() {
    const there = queue.find(o => o.id === op.id);
    if (!there) return answerOf(op.id) ? void revert(op, answerOf(op.id)) : undefined;
    // On its way, or perhaps done without our hearing so: gone from the list now, and taken back once that is known
    if (there === sending || there.unsure) there.undone = true; else drop(there);
    turn++;
    redo();
  };
}
// A change the computer has done, taken back, from what it answered
function revert({ do: what, body, place }, answer, how) {
  if (what === "remove") return (answer.removed || place) && change("save", plain(answer.removed || place), how);
  if (what !== "save") return answer.undo && change("back", { undo: answer.undo }, how);
  if (!body.was) return change("remove", { key: answer.saved.key }, how);
  const { key, was, whole, op, ...to } = body;
  return change("save", { key, ...was, was: to, whole: { ...whole, ...to } }, how);
}

// What a place is, without what makes it the user's: for one that isn't saved any more
export const bare = p => { const { key, note, created, updated, ...rest } = plain(p); return rest; };
const plain = p => { const { saved, place, which, words, order, details, radius, ...rest } = p; return rest; };
// What the edit sheet gives: { name, note }. As the desktop's panel: `was` keeps what came from elsewhere since, `whole` is for one
// removed since
export function save(p, said) {
  const name = said.name.trim().replace(/\s+/g, " "), note = said.note.trim();
  // The address on the card leaves out what is the name already: under another name it is the whole one
  const address = (name === p.name ? p.address : p.full?.length ? p.full : p.address) || [];
  if (!p.saved) {
    const { key, ...rest } = plain(p);
    return change("save", { ...rest, name, note, address });
  }
  const from = { name: p.name, note: p.note || "", address: p.address || [] };
  return change("save", { key: p.key, name, note, address, was: from, whole: { ...plain(p), ...from } });
}
export const remove = p => change("remove", { key: p.key }, { place: p.saved ? p : undefined });
export function giveAddress(which, p, move) {
  const address = (p.full?.length ? p.full : p.address || []).join(", ") || p.name;
  return change("address", { which, lat: p.lat, lng: p.lng, address, move });
}
export const takeAddress = which => change("noaddress", { which });

// MARK: What the view asks

export const own = which => data.places.find(p => p.which === which);
// The saved one a place on the card is, or null: a favourite before a Location at the same spot
export function savedAs(p) {
  const at = p ? data.places.filter(f => same(f, p)) : [];
  return at.find(f => f.key === p.key) || at.find(f => f.saved) || at[0] || null;
}
// Those a search's words are in the name of, Home and Work by their other names too (koti)
export function named(text) {
  const w = text.toLowerCase();
  return data.places.filter(f => f.name.toLowerCase().includes(w) || (f.words || []).some(n => n.startsWith(w)));
}
export function remember(p) {
  data.recents = [bare(p),         // its details are read anew each time: hours change
     ...data.recents.filter(r => !same(r, p))].slice(0, RECENT);
  write(RECENTS, data.recents);
  tell();
}
export function forget(p) {
  const before = data.recents;
  data.recents = before.filter(r => !same(r, p));
  write(RECENTS, data.recents);
  tell();
  return () => { data.recents = before; write(RECENTS, before); tell(); };
}
