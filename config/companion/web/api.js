// The server (protocol.md): the state as it streams in, requests, and the small helpers every part uses.

// heardAt: when the computer last said anything (epoch ms), 0 before it has this load (off.js says when it was last seen)
// failed: the stream has failed at least once this load (until then, not being online is only not yet)
import { setRegion } from "./region.js";
export const store = { state: null, online: false, heardAt: 0, failed: false, listeners: [] };

// Nightdrive's iOS app (bridge 2 and later) can be the computer's microphone (mic.js): its event stream names this page,
// so the server sends that page alone its start and stop (protocol.md › The microphone)
// (randomUUID only in a secure context, which the app's own nightdrive:// address may not count as: getRandomValues then)
export const uuid = () => crypto.randomUUID?.() ??
  [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, "0")).join("");
export const micDevice = window.nightdrive?.version >= 2 ? `app-${uuid()}` : null;
const micListeners = [];
export function onMic(fn) { micListeners.push(fn); }

// Returns its undo: a box that follows the state (question.js) stops when it closes
export function subscribe(fn) {
  store.listeners.push(fn);
  return () => { store.listeners = store.listeners.filter(f => f !== fn); };
}

// Whether the state tells the sessions: not the kept page's before the computer answers (off.js), nor the computer's own
// before it could read them. Until then an empty list isn't "No sessions" (#5954).
export const sessionsKnown = state => Array.isArray(state?.sessions) && !state.cached && state.sessionsKnown !== false;

function changed() { for (const fn of store.listeners) fn(store.state); }

// The state over Server-Sent Events. EventSource reconnects by itself only sometimes: it gives up for good when a
// retry gets an error (the server restarting behind tailscale serve), and on iOS a connection dropped while the app
// slept can stay open in name, silent, the tiles frozen as they were. So the server pings every 15 s, and a stream
// closed or silent for STALE_MS is opened again: checked every few seconds and as soon as the app is back in front.
const STALE_MS = 40000;
const CHECK_MS = 5000;
let es = null, heardAt = 0;

function heard() {
  heardAt = store.heardAt = Date.now();
  if (!store.online) { store.online = true; changed(); }
}

export function connect() {
  es?.close();
  heardAt = Date.now();
  es = new EventSource(micDevice ? `/api/events?mic=${micDevice}` : "/api/events");
  es.addEventListener("state", e => {
    try { store.state = JSON.parse(e.data); } catch { return; }
    setRegion(store.state?.region);
    heardAt = store.heardAt = Date.now();
    store.online = true;
    changed();
  });
  es.addEventListener("ping", heard);
  es.addEventListener("mic", e => {
    heard();
    let command;
    try { command = JSON.parse(e.data); } catch { return; }
    for (const fn of micListeners) fn(command);
  });
  // What is in front here, before a notification of it (front.js)
  es.addEventListener("front", e => {
    heard();
    let detail;
    try { detail = JSON.parse(e.data); } catch { return; }
    dispatchEvent(new CustomEvent("nightdrive:front", { detail }));
  });
  es.onerror = () => { store.online = false; store.failed = true; changed(); };
}

function check() {
  if (!es || es.readyState === EventSource.CLOSED || Date.now() - heardAt > STALE_MS) connect();
}
setInterval(check, CHECK_MS);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") check(); });
window.addEventListener("pageshow", check);
window.addEventListener("online", check);

// A request on a connection that hangs gives up, so a view's refresh every few seconds doesn't pile them up (#4781).
// Each is past the server's own longest wait for it, so a slow answer isn't given up on: a run's log waits up to 30 s
// for `tasks thread`, a task's Do up to 70 s for `tasks show` and `start`.
const GET_TIMEOUT_MS = 45000;
const POST_TIMEOUT_MS = 120000;
export const timeout = ms => (AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined);   // iOS 16+; without it, none

// quiet: no toast when it fails (what the page sends by itself, unasked: mic.js). whole: the answer itself instead of
// true, or { ok: false, error } (a message's bubble says why it didn't get there: pending.js)
export async function post(path, body, { quiet = false, whole = false } = {}) {
  const no = (error, answer) => { quiet || toast(error, true); return whole ? { ...answer, ok: false, error } : false; };
  try {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" },
                                  body: body === undefined ? "" : JSON.stringify(body),
                                  signal: timeout(POST_TIMEOUT_MS) });
    const answer = await r.json().catch(() => ({}));
    if (!r.ok) return no(answer.error || `It didn't work (${r.status})`, answer);
    return whole ? { ...answer, ok: true } : true;
  } catch {
    return no("No connection to the computer");
  }
}

export async function get(path) {
  const r = await fetch(path, { signal: timeout(GET_TIMEOUT_MS) });
  return r.json();
}

let toastTimer;
// action: {label, run}, a button in it (Inbox's Undo after Archive), which keeps it a while longer
export function toast(text, bad = false, action = null) {
  let el = document.querySelector(".toast");
  if (!el) { el = document.createElement("div"); document.body.append(el); }
  el.className = "toast" + (bad ? " bad" : "") + (action ? " with-act" : "");
  el.textContent = text;
  if (action) {
    const b = document.createElement("button");
    b.className = "toast-act";
    b.textContent = action.label;
    b.onclick = () => { el.remove(); action.run(); };
    el.append(b);
  }
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.remove(), action ? 6000 : 2600);
}

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// A sheet over the page; returns it and a close function. A tap on the dark around it closes it: on its click, both
// ends on the dark, so the click doesn't fall through to the tile under it (closed on pointerdown, the New session
// tile got the click and opened the box again), and a press that starts in the sheet (holding its mic) never does.
// onClose runs however it closes; cls is the sheet's own class (small: a question's narrower box).
// hold(): true while a tap outside must not close it (New task while it adds: its answer may need the sheet back)
export function sheet(html, { onClose = () => {}, cls = "", hold = () => false } = {}) {
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  scrim.innerHTML = `<div class="sheet ${cls}" role="dialog">${html}</div>`;
  const close = () => { if (scrim.isConnected) { scrim.remove(); onClose(); } };
  let downOnScrim = false;
  scrim.addEventListener("pointerdown", e => { downOnScrim = e.target === scrim; });
  scrim.addEventListener("click", e => { if (downOnScrim && e.target === scrim && !hold()) close(); });
  document.body.append(scrim);
  return { el: scrim.firstElementChild, close };
}

// A yes-or-no question in a sheet of the page's own, not the browser's confirm() (which looks like another app's and
// names the web address): true for yes, false for Cancel or a tap outside. danger: the yes button in red.
export function ask(title, text, yes, danger = false) {
  return new Promise(resolve => {
    let answer = false;
    const s = sheet(`<div class="row"><span class="sec">${esc(title)}</span></div>
      <div class="ask-text">${esc(text)}</div>
      <div class="row"><span class="spacer"></span><button class="pill no">Cancel</button>
        <button class="pill main yes${danger ? " danger" : ""}">${esc(yes)}</button></div>`,
      { cls: "small", onClose: () => resolve(answer) });
    s.el.querySelector(".no").onclick = s.close;
    s.el.querySelector(".yes").onclick = () => { answer = true; s.close(); };
  });
}

// "12 min", "2 h 5 min" since an epoch second
export function since(epoch) {
  const m = Math.max(0, Math.round((Date.now() / 1000 - epoch) / 60));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

// A press held for HOLD ms: onHold instead of onTap
export function press(el, onTap, onHold, hold = 550) {
  let timer = null, held = false;
  el.addEventListener("pointerdown", () => { held = false; timer = setTimeout(() => { held = true; onHold(); }, hold); });
  const end = () => clearTimeout(timer);
  el.addEventListener("pointerup", () => { end(); if (!held) onTap(); });
  el.addEventListener("pointerleave", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("contextmenu", e => e.preventDefault());
}
