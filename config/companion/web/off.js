// The computer off or out of reach (#4071). Nightdrive's iOS app keeps a copy of this page and opens it from there
// (nightdrive://, protocol.md › The app's copy), so the page comes up with no computer at all: Sessions (its home card
// too), Dictate and Actions are the computer's, so they dim and say so, with when it was last heard from. The app's last look at the
// computer comes from GET /app/info, the app's own answer (in a browser there is none: the page came from the
// computer, so it was heard from this load).
// The theme, the computer's name, the actions, the plugins and the region of the last state are kept here, so a page opened with the
// computer off has its colours, its slots, dimmed, and its tiles (Today's, home.js).
import { get, store, subscribe } from "./api.js";
import { clock } from "./region.js";

export const inApp = location.protocol === "nightdrive:";
const KEEP = "nightdrive.last";      // localStorage: { theme, host, actions, plugins, region } of the last state
const OFF_MS = 10000;                // a connection lost this long is the computer gone, not a blip (app.js dims sooner)
let info = null;                     // the app's: { web, host, seen } (seen: epoch ms of its last answer, or null)
let since = null;                    // when the page last lost the computer
let timer = null;
const listeners = [];                // onOff's: (off, host)

// fn(off, host) when the computer goes off or comes back: the sessions' snapshot (snapshot.js)
export function onOff(fn) { listeners.push(fn); }

// The app's copy's version and its last look at the computer; null in a browser
export async function appInfo() {
  if (!inApp) return null;
  try { info = await get("/app/info"); } catch { info = null; }
  return info;
}

// The last state as kept, made a state the page can show (no sessions, marked cached): before the stream's first
export function keptState() {
  try {
    const k = JSON.parse(localStorage.getItem(KEEP) || "null");
    return k ? { ...k, sessions: [], cached: true } : null;
  } catch { return null; }
}

let keptSig = "";
function keep(state) {
  if (!state || state.cached) return;
  const k = JSON.stringify({ theme: state.theme, host: state.host, actions: state.actions, plugins: state.plugins,
                              region: state.region });
  if (k === keptSig) return;
  keptSig = k;
  try { localStorage.setItem(KEEP, k); } catch { /* private mode, full: the page shows without */ }
}

// "14:32" today, "yesterday 14:32", "Mon 1 Dec 14:32" before
export function when(ms) {
  const d = new Date(ms), now = new Date();
  const time = clock(d);
  const day = n => new Date(n.getFullYear(), n.getMonth(), n.getDate()).getTime();
  const days = Math.round((day(now) - day(d)) / 86400000);
  if (days === 0) return time;
  if (days === 1) return `yesterday ${time}`;
  return `${d.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" })} ${time}`;
}

function note() {
  const host = store.state?.host || info?.host || "The computer";
  const seen = Math.max(store.heardAt || 0, info?.seen || 0);
  return `${host} isn't on` + (seen ? `\nLast seen ${when(seen)}` : "");
}

let wasOff = false;
function show(on) {
  document.body.classList.toggle("machine-off", on);
  if (on !== wasOff) {
    wasOff = on;
    for (const fn of listeners) fn(on, store.state?.host || info?.host || "");
  }
  const text = on ? note() : "";
  for (const el of document.querySelectorAll(".sessions, .dictate, .actions, .tile.needs-computer")) {
    if (on) el.dataset.off = text; else delete el.dataset.off;
  }
}

// Off at once when the page never heard from the computer this load (opened from the app's copy); after OFF_MS when
// it had and lost it. The app's info is asked again then: its last answer may be newer than this page's.
function update(state) {
  keep(state);
  if (store.online) {
    since = null;
    clearTimeout(timer);
    timer = null;
    show(false);
    return;
  }
  if (!store.failed) return;          // still connecting
  if (since === null) since = Date.now();
  const wait = store.heardAt ? OFF_MS - (Date.now() - since) : 0;
  if (wait <= 0) {
    show(true);
    if (inApp) appInfo().then(() => { if (!store.online) show(true); });
  } else if (!timer) {
    timer = setTimeout(() => { timer = null; update(store.state); }, wait);
  }
}

subscribe(update);
// The "last seen" line ages: today's time becomes yesterday's
setInterval(() => { if (document.body.classList.contains("machine-off")) show(true); }, 60000);
