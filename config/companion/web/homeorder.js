// The order the home's tiles were put in (homeedit.js, #5945), one for each kind of device: a phone's grid and an iPad's
// differ. The computer keeps it (the state's `home`, lib/homeorder.py), so it outlives the app. Here only one the
// computer hasn't taken yet is kept, made with it off: it is shown meanwhile and sent once the computer is back.
import { post, store, subscribe } from "./api.js";

const KEEP = "nightdrive.home.order";      // localStorage: { phone: [ids], pad: [ids] }, those not taken yet
const RETRY_MS = 30000;
const SEEN_MS = 10000;       // the state has what it took within this; then the state's own is the truth again
// The device's own size, not the window's: an iPad's narrow window or a phone on its side is still what it is
export const kind = () => Math.min(screen.width, screen.height) <= 600 ? "phone" : "pad";

let mine = {};
try { mine = JSON.parse(localStorage.getItem(KEEP) || "null") || {}; } catch { /* none kept */ }
let sending = false, triedAt = -Infinity, takenAt = 0;

function keep() {
  try {
    if (Object.keys(mine).length) localStorage.setItem(KEEP, JSON.stringify(mine)); else localStorage.removeItem(KEEP);
  } catch { /* private mode: this page alone has it */ }
}

export const order = () => mine[kind()] || store.state?.home?.[kind()] || [];

// The tiles in that order; one it doesn't name (a new app) after them, in the home's own order
export function arranged(list) {
  const ids = order(), at = t => { const i = ids.indexOf(t.id); return i < 0 ? ids.length : i; };
  return [...list].sort((a, b) => at(a) - at(b));       // (a stable sort)
}

// Whether the order is known: before the computer has said (an app opened with it off, its last state from before this),
// one made here would take the place of one it may have
export const known = () => !!(mine[kind()] || store.state?.home);

// The order to keep when the tile id was put in its place in shown (the ids on the page): the page's own, and one that
// isn't on it now but was once (Forge's, between prints) stays after the one it came after, id aside
export function moved(ids, shown, id) {
  const all = [...shown], old = ids.filter(i => i !== id);
  old.forEach((i, n) => { if (!all.includes(i)) all.splice(n ? all.indexOf(old[n - 1]) + 1 : 0, 0, i); });
  return all;
}

async function send() {
  const k = Object.keys(mine)[0];
  if (!k || sending || takenAt || !store.online || Date.now() - triedAt < RETRY_MS) return;
  sending = true;
  triedAt = Date.now();
  const ids = mine[k], ok = await post(`/api/home/${k}`, { order: ids }, { quiet: true });
  sending = false;
  if (ok && mine[k] === ids) takenAt = Date.now();     // still shown from here until the state has it
  if (mine[k] !== ids) { triedAt = -Infinity; send(); }       // moved again meanwhile
}

export function setOrder(ids) {
  mine[kind()] = ids;
  keep();
  takenAt = 0;
  triedAt = -Infinity;
  send();
}

// Before the home's own (home.js imports this first): what the computer has now is no longer kept here
subscribe(state => {
  if (takenAt && state && !state.cached) {
    const k = Object.keys(mine)[0];
    if (JSON.stringify(state.home?.[k]) === JSON.stringify(mine[k]) || Date.now() - takenAt > SEEN_MS) {
      delete mine[k];
      takenAt = 0;
      triedAt = -Infinity;
      keep();
    }
  }
  send();
});
