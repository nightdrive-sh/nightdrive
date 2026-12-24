// Ask Claude's conversation for the page (#4397): the desktop's latest one (lib/ask.py), read as its toast reads it.
// The state's `ask` says which it is and how long its events are; as they grow, the new ones are fetched
// (GET /api/ask?id&from) and read by the desktop's own AskClaudeEvents.js (shared/, lib/sharedjs.py), into the
// entries its toast shows: { kind: "you", text, heard }, { kind: "step", id, glyph, text, state }, { kind: "text" },
// { kind: "error" }, { kind: "results", from, to }. `conv` is the object that file reads into (AskClaudeSession.qml's
// part of it): add, update, flush, live, busy …
// A request (askClaude) goes on with this conversation, or starts a new one after New (fresh) or 15 minutes idle,
// which the server decides as the desktop does.
// With the computer off, Nightdrive's iOS app sends these requests to the Hub's Ask Claude instead (#4422, its
// HubAskAPI; config/hub/ask, #4421): the same requests and events, its conversation of its own, with Claude reaching
// only Tasks, Notes, Inbox and Podcasts there. No state stream comes from it, so its GET /api/ask/state is asked for now and then
// (often while a request runs) in place of the state's `ask`; its "hub": true says it is there, and the tile isn't
// dimmed (tilecards.js), the view says so (ask.js). Without one (no hub-ask, no Hub, a browser) it answers 404/503.
// The view shows the newer of the two conversations, not the one it reaches (#5105, askpick.js): the other's is what
// was read of it, kept here and in localStorage, and a request then starts a new conversation where it goes.
import { store, subscribe, toast } from "./api.js";
import { inApp, onOff } from "./off.js";
import { brief, pick, trim } from "./askpick.js";

const Events = await import("./shared/AskClaudeEvents.js").catch(() => null);
const Unsure = await import("./shared/AskClaudeUnsure.js").catch(() => null);

export const shared = !!(Events && Unsure);     // a copy of Companion without the desktop's files: no view
const listeners = [];
export function onAsk(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(conv); };

// The Hub's Ask Claude while the computer is off: its last /api/ask/state ({ ask, limit, hub: true }), or null
let hub = null, off = false, hubTimer = null;
const HUB_BUSY_MS = 1500, HUB_IDLE_MS = 20000;
export const onHub = () => !!hub;

// What is known of each machine's latest conversation ({ id, at, ended, status }, askpick.brief), and the shown one's
// entries (conv: { source, id, from, entries, cards, dictated, unsure }), kept for when its machine is out of reach
const KEEP = "nightdrive.ask";
const KEEP_MOST = 300000;      // characters of the kept entries' JSON
let kept = {};
try { kept = JSON.parse(localStorage.getItem(KEEP) || "null") || {}; } catch { /* none kept */ }
let keptSig = JSON.stringify(kept);
function save() {
  const sig = JSON.stringify(kept);
  if (sig === keptSig) return;
  keptSig = sig;
  try { localStorage.setItem(KEEP, sig); } catch { /* private mode, full: kept for this load only */ }
}
// A request's conversation, before its machine's state has it: a state looked at before (the old id, or none while the
// new one starts) would put the other conversation back for a moment
const GUESS_MS = 30000;
let guess = null;     // { source, id, until }
function know(source, ask) {
  if (guess?.source === source && Date.now() < guess.until && ask?.id !== guess.id) return;
  const b = brief(ask);
  if (JSON.stringify(b) === JSON.stringify(kept[source] || null)) return;
  kept[source] = b;
  save();
}
// The computer's state, while it is the computer's own (not the kept one a page opened with it off shows)
const computerAsk = () => !off && store.state && !store.state.cached ? store.state.ask : undefined;
// Where a request goes now: "hub", "computer" or "" (neither there)
const route = () => hub ? "hub" : computerAsk() !== undefined ? "computer" : "";
// Which conversation the page shows: the newer one (askpick.js)
const shown = () => pick(kept.computer, kept.hub, route());
// Its state: the machine's own while requests reach it, else what was kept of it
function latest() {
  const s = shown();
  if (!s) return null;
  const live = s !== route() ? null : s === "hub" ? hub.ask : computerAsk();
  return live?.id === kept[s]?.id ? live : kept[s];      // a state before the request's (know) isn't the shown one
}
// The shown conversation is the other machine's: "computer" or "hub", else "" (the view says a request starts anew)
export const elsewhere = () => { const s = shown(), r = route(); return s && r && s !== r ? s : ""; };

async function hubLook() {
  clearTimeout(hubTimer);
  hubTimer = null;
  if (!off || !inApp) return;
  let got = null;
  try {
    const r = await fetch("/api/ask/state");
    if (r.ok) got = await r.json();
  } catch { /* not there: the tile stays dimmed */ }
  if (!off) return;
  const was = !!hub;
  hub = got?.hub ? got : null;
  if (hub) know("hub", hub.ask);
  if (was !== !!hub) document.body.classList.toggle("hub-ask", !!hub);
  changed();
  load();
  hubTimer = setTimeout(hubLook, hub && (conv.busy || hub.ask?.running) ? HUB_BUSY_MS : HUB_IDLE_MS);
}

onOff(isOff => {
  off = isOff;
  if (off) return hubLook();
  clearTimeout(hubTimer);
  hubTimer = null;
  if (!hub) return;
  hub = null;              // the computer back: the newer of its conversation and the Hub's (load)
  document.body.classList.remove("hub-ask");
  changed();
  load();
});
// The page opened with the computer already off: off.js said so before this module (its shared files' import) was in
if (document.body.classList.contains("machine-off")) { off = true; hubLook(); }

export const conv = {
  id: "", source: "", from: 0, entries: [], live: "", busy: false, dictated: false, unsure: false, turnAt: 0, cards: [],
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
  // "unsure", "error" or "": the finished dictated request needs a look (#3122), shown large; never the other
  // machine's, which a request doesn't go on with
  look() { return this.busy || !Unsure || elsewhere() ? "" : Unsure.look(this.entries, this.dictated, this.unsure); },
};

function reset(id, source = "", restore = true) {
  Object.assign(conv, { id, source, from: 0, entries: [], live: "", busy: false, dictated: false, unsure: false,
                        turnAt: 0, cards: [], loaded: false, whole: false });
  // what was kept of it: its machine out of reach shows that, and its own goes on reading from where it was (one cut
  // to its latest entries is read whole again there)
  const k = kept.conv;
  if (restore && id && k?.id === id && k.source === source && Array.isArray(k.entries) && !(k.cut && source === route())) {
    Object.assign(conv, { from: Number(k.from) || 0, entries: k.entries, cards: Array.isArray(k.cards) ? k.cards : [],
                          dictated: !!k.dictated, unsure: !!k.unsure, loaded: true, whole: !!k.cut });
  }
}

// The shown conversation's entries kept, between turns only: one read halfway would go on wrong
function keepConv() {
  if (!conv.id || !conv.source || conv.busy || conv.live !== "" || !conv.loaded || conv.from === Infinity) return;
  kept.conv = { source: conv.source, id: conv.id, from: conv.from, entries: trim(conv.entries, KEEP_MOST),
                cards: conv.cards, dictated: conv.dictated, unsure: conv.unsure };
  kept.conv.cut = kept.conv.entries.length < conv.entries.length;
  save();
}

let loading = false, cardsWanted = false, wasElsewhere = "";
async function load() {
  const source = shown(), want = latest();
  if (elsewhere() !== wasElsewhere) { wasElsewhere = elsewhere(); changed(); }   // the view's line about it
  if (loading || !Events || !want?.id) return;
  // read whole again where its machine serves it: one left in a turn, or kept cut (`whole`)
  if (want.id !== conv.id || source !== conv.source || (conv.whole && source === route())) {
    reset(want.id, source);
    conv.fresh = false;
    if (source !== route()) changed();
  }
  if (source !== route()) {              // the other machine's: only what was read of it (it doesn't serve it)
    if (conv.busy || conv.live !== "") {
      // a turn it was in when its machine went: what came of it, stopped here, so the view can ask the other
      conv.flush();
      conv.update(e => e.kind === "step" && e.state === "run", () => ({ state: "stop" }));
      Object.assign(conv, { busy: false, whole: true });
      changed();
    }
    return;
  }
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
    keepConv();
  } catch { /* the next state tries again */ }
  loading = false;
  changed();
  const now = latest();
  if (now?.id && (now.id !== conv.id || shown() !== conv.source || (shown() === route() && now.size > conv.from))) load();
}

async function loadCards() {
  cardsWanted = false;
  try {
    const got = await (await fetch(`/api/ask/results?id=${encodeURIComponent(conv.id)}`)).json();
    conv.cards = Array.isArray(got.cards) ? got.cards : [];
  } catch {}
}

// A request: the server starts the turn (ask-claude --start), and the state brings its events. False when it didn't go
// attach: the paths of pictures sent first (POST /api/pictures, msgpics.js, #4793), which ask-claude --attach takes
export async function askClaude(text, dictated = false, attach = []) {
  const words = String(text || "").trim();
  if (!words && attach.length) toast("Say what to ask about the picture");
  if (!words) return false;
  const to = route(), other = !!elsewhere();     // as it was sent: the route may change before the answer
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" },
                                       // the other machine's conversation shown: it can't go on here, so one starts
                                       body: JSON.stringify({ text: words, dictated, fresh: conv.fresh || other,
                                                            ...(attach.length ? { attach } : {}) }) });
    const got = await r.json().catch(() => ({}));
    if (!r.ok) { toast(got.error || `It didn't work (${r.status})`, true); return false; }
    // the machine that answered: the Hub's says so; else by the conversation it went on with, else where it was sent
    const by = got.hub === true || got.id === kept.hub?.id ? "hub" : got.id === kept.computer?.id ? "computer" : to || "computer";
    if (got.id) {
      guess = { source: by, id: got.id, until: Date.now() + GUESS_MS };
      know(by, { id: got.id, at: Date.now() });       // the newest now, before its state says so
    }
    if (got.id && (got.id !== conv.id || conv.source !== by)) reset(got.id, by);
    conv.fresh = false;
    conv.busy = true;      // until its own lines say so: the button shows Stop at once
    changed();
    if (hub) hubLook();    // its events come with the next look, not a state stream
    return true;
  } catch {
    toast(hub ? "No connection to the Hub" : "No connection to the computer", true);
    return false;
  }
}

export async function stop() {
  await fetch("/api/ask/cancel", { method: "POST", headers: { "X-Companion": "1" } }).catch(() => {});
  if (hub) hubLook();
}

// New: an empty conversation on the page; the computer's goes on as it was until the next request
export function fresh() {
  if (conv.busy) return toast("Claude is still on the last request", true);
  const id = conv.id;
  reset(id, conv.source, false);
  conv.from = Infinity;      // its events aren't read again
  conv.loaded = true;
  conv.fresh = true;
  changed();
}

// A card's file, served only as a card names it (lib/ask.py)
export const fileUrl = name => `/api/ask/files/${encodeURIComponent(name)}?id=${encodeURIComponent(conv.id)}`;

// When the latest conversation last changed (the view's "Answered 14:32")
export const latestAt = () => { const a = latest(); return a?.at ? a.ended || a.at : 0; };

// The tile's line: what it is doing or how the last request went; on the Hub, that it is the Hub's
export function tileState() {
  const a = latest();
  if (hub) return a?.running ? `<span class="need"><i></i>Working</span>` : "<span>On the Hub</span>";
  if (store.state?.cached || off) return "";
  if (!a?.id) return "<span>Ask anything</span>";
  // the state alone (#4414): a small tile has one line under its name, and the request and its answer are in the view
  if (a.running) return `<span class="need"><i></i>Working</span>`;
  const how = a.status === "error" || a.status === "timeout" ? "Didn't answer" : a.status === "cancelled" ? "Stopped" : "Answered";
  return `<span>${how}</span>`;
}

subscribe(() => {
  const a = computerAsk();
  if (a !== undefined) know("computer", a);
  load();
});
