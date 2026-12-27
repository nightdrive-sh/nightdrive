// Where the page was, over its own Reload (#6129; newversion.js): the views open, what is open in each and how far it
// was scrolled, opened again after the load with the same steps in the browser's history, so Back goes as it went.
// Only after that button and only once: an opening, and a reload of any other kind, brings the home.
// A view says two things here (returning), and nothing else in it knows of a reload:
//   on(state)     whether a step in the history is this view's
//   now(steps)    what is open in it, for JSON; steps: its own steps' states, the first first. null: it isn't open (the
//                 browser's Forward goes to the step of a view closed since)
//   open(saved)   opens the view there again; what isn't there any more is left at its list
// The scrolls and the words in the fields are kept for every view alike (returnscroll.js).
// The place stays on the device and for a moment: in sessionStorage, or, when the app before bridge 4 goes from its copy
// to the computer's own page (reload.js), whose storage is another's, after the address's #, which no request carries.
import { based, toBase } from "./stepbase.js";
import { settle, spots } from "./returnscroll.js";
import { still } from "./viewslide.js";

const KEEP = "nightdrive.return";
const HASH = "#return=";
const FRESH_MS = 120000;      // older than this it is another opening's; the app brings the new files before it loads
const STEP_MS = 10000;        // what a view waits for (its list, the computer) before it opens as it is
const LOOK_MS = 50;
const views = new Map();      // name → { on, now, open }
const extras = new Map();     // name → { now, open, after }

export function returning(name, view) { views.set(name, view); }
// Something of the page that is no view: put back before the views open, or after them (after)
export function returningToo(name, extra) { extras.set(name, extra); }

let left = false;             // the user does something of their own meanwhile: the rest isn't opened over it
// For a view's open(): waits until look() says yes; false when it never does, or the user went on by themselves
export async function until(look, ms = STEP_MS) {
  for (const end = Date.now() + ms; !left && Date.now() < end;) {
    if (look()) return true;
    await new Promise(r => setTimeout(r, LOOK_MS));
  }
  return false;
}

// The place now, the page's history at its first step after it. Asked for again, as the load didn't come, the steps are
// gone while the views still show: those it passed the first time are still what is open
let steps = [];
export async function place() {
  const { scrolls, words } = spots();
  steps = [...steps, ...await toBase()];
  const open = [];
  for (const s of steps) {
    for (const [name, v] of views) {
      if (!v.on(s) || open.some(o => o.name === name)) continue;
      const saved = v.now(steps.filter(v.on));
      if (saved) open.push({ name, saved });
    }
  }
  const more = {};
  for (const [name, x] of extras) more[name] = x.now();
  return { at: Date.now(), open, more, scrolls, words };
}

export const stow = kept => { try { sessionStorage.setItem(KEEP, JSON.stringify(kept)); } catch { /* the home then */ } };
export const inAddress = kept => HASH + encodeURIComponent(JSON.stringify(kept));

// The kept place, gone from where it was at once: it is opened once, whatever comes of it. One in the address counts
// only in the app that puts it there: in a browser any site's link could have one, with words in the fields
const hops = () => !!window.nightdrive && (window.nightdrive.version || 0) < 4;
function taken() {
  let text = null;
  try { text = sessionStorage.getItem(KEEP); sessionStorage.removeItem(KEEP); } catch { /* none kept */ }
  try {
    if (location.hash.startsWith(HASH)) {
      const there = location.hash.slice(HASH.length);
      history.replaceState(history.state, "", location.pathname + location.search);
      if (hops()) text = decodeURIComponent(there);
    }
    const kept = JSON.parse(text);
    return kept && Math.abs(Date.now() - kept.at) < FRESH_MS ? kept : null;
  } catch { return null; }
}

// Out of what opened, each view hearing its step back as with the browser's Back (the drawer over a view has its own
// history.back, drawerstep.js)
async function home() {
  for (let i = 0; i < 50 && history.state; i++) {
    await new Promise(done => { addEventListener("popstate", () => setTimeout(done, 0), { once: true }); setTimeout(done, 1000); History.prototype.back.call(history); });
  }
}

// After a load (app.js): the place opened, if the page's Reload left one
export async function openPlace() {
  const kept = taken();
  await based;
  if (!kept) return;
  const own = () => { left = true; };
  addEventListener("pointerdown", own, true);
  addEventListener("keydown", own, true);
  still(true);           // there as it was, not sliding in
  try {
    const put = async after => { for (const [name, x] of extras) if (!!x.after === after && kept.more?.[name]) await x.open(kept.more[name]); };
    await put(false);
    // The scrolls and words are put as what they are in comes, a view's while the next waits for its own data too
    const under = settle(kept.scrolls || [], kept.words || [], () => left);
    for (const { name, saved } of kept.open || []) {
      if (left) break;
      await views.get(name)?.open(saved);
    }
    await put(true);
    under();
  } catch (e) {
    console.warn("The page's place:", e);
    await home();
  } finally {
    still(false);
    removeEventListener("pointerdown", own, true);
    removeEventListener("keydown", own, true);
  }
}
