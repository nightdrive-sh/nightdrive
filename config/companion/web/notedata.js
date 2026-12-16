// The Notes view's data (#4074, protocol.md › The Notes view): GET /api/notes, /api/notes/search and /api/notes/note,
// POST /api/notes/save|refile|trash. In Nightdrive's iOS app the app answers them itself, from its own copy of ~/Notes
// synced through the Hub, so they work with the computer off and with no network; in a browser the computer answers
// them through the `notes` command. Either way the same JSON, so this file doesn't know which.

import { inApp } from "./off.js";
import { clock } from "./region.js";
import { holder } from "./synchold.js";
export const data = { notes: [], folders: [], tags: [], version: "", sync: null, source: "", error: "", loaded: false };
const listeners = [];
export function onNotes(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(data); };

// An answer that isn't 2xx throws an Error with its words and, for a save that lost to another (409), the note as it
// is now (e.note)
async function call(path, body, more = {}) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: JSON.stringify(body), ...more });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(answer.error || `It didn't work (${r.status})`);
    e.status = r.status;
    e.note = answer.note || null;
    throw e;
  }
  return answer;
}

// The app's copy half way through its sync isn't drawn (synchold.js, #5239)
const held = holder();

export async function load() {
  try {
    const got = await call(`/api/notes${data.version ? `?since=${encodeURIComponent(data.version)}` : ""}`);
    if (held(got, data)) {
      data.sync = got.sync;
      return changed();
    }
    if (!got.same) Object.assign(data, { notes: got.notes || [], folders: got.folders || [], tags: got.tags || [] });
    Object.assign(data, { version: got.version || "", sync: got.sync || null, source: got.source || "", error: "",
                          loaded: true });
  } catch (e) {
    data.error = e.message || "No answer";
  }
  changed();
}

// The next look reads it all again: a change made here made it newer
const stale = () => { data.version = ""; };

export const search = q => call(`/api/notes/search?q=${encodeURIComponent(q)}`);
export const readNote = id => call(`/api/notes/note?id=${encodeURIComponent(id)}`).then(r => r.note);
export const fileUrl = id => `/api/notes/file?id=${encodeURIComponent(id)}`;

// {id, text, expect} a note's whole text, while it is still the text of expect; {folder, text} a new one. It gives up
// after SAVE_MAX_MS, as the next save waits for it. last: the page is going, so the browser is asked to send it anyway
// (keepalive: at most 64 KiB, and not in the app, whose own answerer it would go past)
const SAVE_MAX_MS = 20000, KEEPALIVE_MAX = 60000;
export async function save(fields, last = false) {
  const keepalive = last && !inApp && new Blob([JSON.stringify(fields)]).size < KEEPALIVE_MAX;
  const { note } = await call("/api/notes/save", fields, { keepalive, signal: AbortSignal.timeout?.(SAVE_MAX_MS) });
  stale();
  return note;
}

// The file named after its title, if it was named after `was` (the window's own, on leaving a note written in)
export async function refile(id, was) {
  const got = await call("/api/notes/refile", { id, was });
  stale();
  return got.note;
}

export async function trash(id) {
  await call("/api/notes/trash", { id });
  stale();
  data.notes = data.notes.filter(n => n.id !== id);
  changed();
}

// "13:31" today, "Yesterday", "Thu" this week, else "19 Nov" (the desktop list's Regional.relative)
export function when(iso) {
  const t = new Date(iso);
  if (isNaN(t)) return "";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const day = 864e5;
  if (t >= today) return clock(t);
  if (t >= today - day) return "Yesterday";
  if (t >= today - 6 * day) return t.toLocaleDateString("en-GB", { weekday: "short" });
  const opts = { day: "numeric", month: "short" };
  if (t.getFullYear() !== today.getFullYear()) opts.year = "numeric";
  return t.toLocaleDateString("en-GB", opts);
}

// A tag's notes take in the tags nested in it (#work takes #work/plans), as tags.py's has_tag
export const hasTag = (n, tag) => (n.tags || []).some(t => t.toLowerCase() === tag.toLowerCase() ||
                                                         t.toLowerCase().startsWith(tag.toLowerCase() + "/"));
export const under = (folder, sub) => !folder || sub === folder || sub.startsWith(folder + "/");

// The note's title as the first heading has it, else its file name (store.title_of), for a note not yet saved
export function titleOf(text, id = "") {
  for (const line of String(text || "").split("\n")) {
    if (!line.trim()) continue;
    const m = line.match(/^#{1,6}\s+(.+?)\s*#*\s*$/);
    return m ? m[1] : (id.split("/").pop() || "").replace(/\.md$/, "");
  }
  return (id.split("/").pop() || "").replace(/\.md$/, "");
}
