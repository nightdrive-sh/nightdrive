// Ask Claude's conversation for the page (#4397): the desktop's latest one (lib/ask.py), read as its toast reads it.
// The state's `ask` says which it is and how long its events are; as they grow, the new ones are fetched
// (GET /api/ask?id&from) and read by the desktop's own AskClaudeEvents.js (shared/, lib/sharedjs.py), into the
// entries its toast shows: { kind: "you", text, heard }, { kind: "step", id, glyph, text, state }, { kind: "text" },
// { kind: "error" }, { kind: "results", from, to }. `conv` is the object that file reads into (AskClaudeSession.qml's
// part of it): add, update, flush, live, busy …
// A request (askClaude) goes on with this conversation, or starts a new one after New (fresh) or 15 minutes idle,
// which the server decides as the desktop does.
import { store, subscribe, toast } from "./api.js";

const Events = await import("./shared/AskClaudeEvents.js").catch(() => null);
const Unsure = await import("./shared/AskClaudeUnsure.js").catch(() => null);

export const shared = !!(Events && Unsure);     // a copy of Companion without the desktop's files: no view
const listeners = [];
export function onAsk(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(conv); };

export const conv = {
  id: "", from: 0, entries: [], live: "", busy: false, dictated: false, unsure: false, turnAt: 0, cards: [],
  fresh: false,        // New pressed: the view is empty until the next request, which starts a conversation
  loaded: false,
  add(e) { this.entries = this.entries.concat([e]); },
  update(pred, change) { this.entries = this.entries.map(e => pred(e) ? Object.assign({}, e, change(e)) : e); },
  // An answer's block as it ends: a dictated request's is read for Claude's unsure mark, which isn't shown
  flush() {
    if (this.live === "") return;
    const t = this.live.trim();
    this.live = "";
    if (this.dictated) this.unsure = Unsure.unsure(t);
    this.add({ kind: "text", text: this.dictated ? Unsure.strip(t) : t });
  },
  newTurn() {},
  checkChanges() {},
  ended() {},
  reloadCards() { cardsWanted = true; },
  // "unsure", "error" or "": the finished dictated request needs a look (#3122), shown large
  look() { return this.busy || !Unsure ? "" : Unsure.look(this.entries, this.dictated, this.unsure); },
};

function reset(id) {
  Object.assign(conv, { id, from: 0, entries: [], live: "", busy: false, dictated: false, unsure: false, turnAt: 0,
                        cards: [], loaded: false });
}

let loading = false, cardsWanted = false;
async function load() {
  const want = store.state?.ask;
  if (loading || !Events || !want?.id) return;
  if (want.id !== conv.id) { reset(want.id); conv.fresh = false; }
  if (want.size <= conv.from && conv.loaded) return;
  loading = true;
  try {
    for (;;) {
      const id = conv.id;
      const r = await fetch(`/api/ask?id=${encodeURIComponent(id)}&from=${conv.from}`);
      if (!r.ok) break;
      const got = await r.json();
      if (conv.id !== id) break;          // another conversation meanwhile: the next state reads that one
      for (const ev of got.lines || []) Events.read(conv, JSON.stringify(ev));
      conv.from = got.next;
      if (!got.more) break;
    }
    conv.loaded = true;
    if (cardsWanted) await loadCards();
  } catch { /* the next state tries again */ }
  loading = false;
  changed();
  if (store.state?.ask?.id !== conv.id || store.state.ask.size > conv.from) load();
}

async function loadCards() {
  cardsWanted = false;
  try {
    const got = await (await fetch(`/api/ask/results?id=${encodeURIComponent(conv.id)}`)).json();
    conv.cards = Array.isArray(got.cards) ? got.cards : [];
  } catch {}
}

// A request: the server starts the turn (ask-claude --start), and the state brings its events. False when it didn't go
export async function askClaude(text, dictated = false) {
  const words = String(text || "").trim();
  if (!words) return false;
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" },
                                       body: JSON.stringify({ text: words, dictated, fresh: conv.fresh }) });
    const got = await r.json().catch(() => ({}));
    if (!r.ok) { toast(got.error || `It didn't work (${r.status})`, true); return false; }
    if (got.id && got.id !== conv.id) reset(got.id);
    conv.fresh = false;
    conv.busy = true;      // until its own lines say so: the button shows Stop at once
    changed();
    return true;
  } catch {
    toast("No connection to the computer", true);
    return false;
  }
}

export async function stop() {
  await fetch("/api/ask/cancel", { method: "POST", headers: { "X-Companion": "1" } }).catch(() => {});
}

// New: an empty conversation on the page; the computer's goes on as it was until the next request
export function fresh() {
  if (conv.busy) return toast("Claude is still on the last request", true);
  const id = conv.id;
  reset(id);
  conv.from = Infinity;      // its events aren't read again
  conv.loaded = true;
  conv.fresh = true;
  changed();
}

// A card's file, served only as a card names it (lib/ask.py)
export const fileUrl = name => `/api/ask/files/${encodeURIComponent(name)}?id=${encodeURIComponent(conv.id)}`;

// The tile's line: what it is doing or how the last request went
export function tileState() {
  const a = store.state?.ask;
  if (store.state?.cached) return "";
  if (!a?.id) return "<span>Ask anything</span>";
  // the state alone (#4414): a small tile has one line under its name, and the request and its answer are in the view
  if (a.running) return `<span class="need"><i></i>Working</span>`;
  const how = a.status === "error" || a.status === "timeout" ? "Didn't answer" : a.status === "cancelled" ? "Stopped" : "Answered";
  return `<span>${how}</span>`;
}

subscribe(() => load());
