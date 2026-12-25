// The user's own places in the Maps view (#6020, protocol.md › Maps): Home, Work and Favourites, the desktop's list, read and changed
// through the computer (/api/maps), whose Hub sync takes a change on to the others. The page keeps the last list and the
// changes the computer hasn't had, so the places open and can be changed with it off: a change shows at once, waits in the queue
// and goes when the computer answers. Shown is always the computer's list with the queue done on it, so an undo of one
// that waits is only taking it out.
// Recents, the places looked up last, are the device's own, as they are each computer's.
import { store, subscribe, toast } from "./api.js";
import { keyOf } from "./mapskey.js";

const KEEP = "nightdrive.maps", RECENTS = "nightdrive.maps.recents";
const RECENT = 20;
const TRIES = 5;             // a change the computer fails at this many times is dropped, and said
const NAMES = { home: "Home", work: "Work" };
const GLYPHS = { home: "house", work: "briefcase" };

const read = (key, none) => { try { return JSON.parse(localStorage.getItem(key)) ?? none; } catch { return none; } };
const write = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private, full: shown, not kept */ } };

const old = read(KEEP, {});
let base = old.places || [], queue = old.queue || [], loaded = !!old.places;
export const data = { places: [], loaded, waiting: 0, recents: read(RECENTS, []) };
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
function redo() {
  data.places = queue.reduce(apply, base)
    .sort((a, b) => first(a) - first(b) || by(a.name.toLowerCase(), b.name.toLowerCase()) || by(a.key, b.key));
  data.loaded = loaded;
  data.waiting = queue.length;
  write(KEEP, { places: loaded ? base : undefined, queue });
  tell();
}
redo();

// MARK: The computer

let sending = null, asking = false;      // the change on its way; a look at the list under way
const heads = { "Content-Type": "application/json", "X-Companion": "1" };

async function flush() {
  if (sending) return;
  while (queue.length) {
    const op = sending = queue[0];
    let r = null, answer = {};
    try {
      r = await fetch(`/api/maps/${op.do}`, { method: "POST", headers: heads, body: JSON.stringify(op.body) });
      answer = await r.json().catch(() => ({}));
    } catch { /* no connection: it waits */ }
    sending = null;
    if (r?.ok) { base = answer.places; loaded = true; }
    else if ([400, 409, 413].includes(r?.status)) toast(answer.error || "It didn't work", true);
    else {
      if (r?.status === 502) op.tries = (op.tries || 0) + 1;
      if (!(op.tries >= TRIES)) { settle(op, null); return redo(); }
      toast(answer.error || "It didn't work", true);
    }
    queue = queue.filter(o => o !== op);
    redo();
    settle(op, r?.ok ? answer : false);
  }
}
// An attempt's end, for an undo that waits for it: the computer's answer, false when it refused, null when it still waits
function settle(op, answer) {
  op.answer = answer;
  for (const fn of op.after?.splice(0) || []) fn();
}

// The computer's list, after what waits has gone
export async function load() {
  if (asking) return;
  asking = true;
  try {
    await flush();
    if (queue.length) return;
    const r = await fetch("/api/maps");
    if (!r.ok) return;
    const got = await r.json();
    if (queue.length || sending) return;            // changed here meanwhile: the answer to that has the list
    base = got.places;
    loaded = true;
    redo();
  } catch { /* off: the kept list shows */ } finally { asking = false; }
}

let seen = "", was = false;
subscribe(state => {
  if (!store.online || state?.cached || !(state?.plugins || []).includes("maps")) { was = false; return; }
  if (was && seen === state.maps && !queue.length) return;
  if (was && seen === state.maps) return void flush();
  was = true;
  seen = state.maps;
  load();
});

// Does a change: at once here, on the computer when it answers. → undo()
function change(what, body, back) {
  const op = { do: what, body };
  for (const k of ["after", "answer"]) Object.defineProperty(op, k, { value: k === "after" ? [] : null, writable: true });    // not kept with the queue
  queue.push(op);
  redo();
  flush();
  return async function undo() {
    if (sending === op) {
      await new Promise(yes => op.after.push(yes));
      return undo();
    }
    if (queue.includes(op)) {
      queue = queue.filter(o => o !== op);
      return redo();
    }
    if (op.answer) back?.(op.answer);
  };
}

const plain = p => { const { saved, place, which, words, details, radius, ...rest } = p; return rest; };
// What the edit sheet gives: { name, note }. As the desktop's panel: `was` keeps what came from elsewhere since, `whole` is for one
// removed since
export function save(p, said) {
  const name = said.name.trim().replace(/\s+/g, " "), note = said.note.trim();
  // The address on the card leaves out what is the name already: under another name it is the whole one
  const address = (name === p.name ? p.address : p.full?.length ? p.full : p.address) || [];
  if (!p.saved) {
    const { key, ...rest } = plain(p);
    return change("save", { ...rest, name, note, address }, a => remove(a.saved));
  }
  return edit(p, { name: p.name, note: p.note || "", address: p.address || [] }, { name, note, address });
}
const edit = (p, from, to) => change("save", { key: p.key, ...to, was: from, whole: { ...plain(p), ...from } }, () => edit(p, to, from));
export const remove = p => change("remove", { key: p.key }, a => a.removed && change("save", plain(a.removed)));
export function giveAddress(which, p, move) {
  const address = (p.full?.length ? p.full : p.address || []).join(", ") || p.name;
  return change("address", { which, lat: p.lat, lng: p.lng, address, move }, a => change("back", { undo: a.undo }));
}
export const takeAddress = which => change("noaddress", { which }, a => change("back", { undo: a.undo }));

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
  const { details, ...rest } = p;          // read anew each time: hours change
  data.recents = [rest, ...data.recents.filter(r => !same(r, p))].slice(0, RECENT);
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
