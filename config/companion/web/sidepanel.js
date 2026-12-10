// The side panel (#4201): Dictate and Actions, shown and hidden with the button in the top bar's right corner (app.js).
// Wide (an iPad) it stands beside every page, the home's column and an app's view alike (#4991): a view over the whole
// screen (.detail) ends at its left edge (body.side-beside, viewbar.css). Whether it shows follows Away (presence.js):
// at the computer it is open, as Dictate types into the computer's window, and away it is closed, so a conversation has
// the whole width. The button turns it either way, and that choice is kept for the Away state it was made in
// (localStorage): Away changing brings back that state's. On a phone (PHONE) it slides in over the page from the right
// and starts closed each time, since one left open would cover the page at the next opening. A tap beside it (the
// scrim) or Escape closes it there.
import { store, subscribe } from "./api.js";
import { away } from "./presence.js";

const KEEP = { here: "companion.side.here", away: "companion.side.away" };   // localStorage: "shown" or "hidden"
const DEFAULT = { here: true, away: false };
const PHONE = "(max-width: 600px)";     // as app.css's phone width, where it slides over
// Where Notes and Inbox show their list and what is open side by side (one at a time below it): a landscape screen
// wide enough, and the panel not beside them taking its 380 px (an iPad on its side then has a view an upright one's
// width)
const WIDE = "(min-width: 900px) and (orientation: landscape)";

const phone = matchMedia(PHONE);
const wideScreen = matchMedia(WIDE);
const board = document.querySelector(".board");
const scrim = document.createElement("div");
scrim.className = "side-scrim";
board.append(scrim);

// The choice before #4991, one for both states, means nothing now
try { localStorage.removeItem("companion.side"); } catch { /* private mode */ }

const mode = () => away() ? "away" : "here";
function kept(m) {
  try {
    const v = localStorage.getItem(KEEP[m]);
    if (v === "shown" || v === "hidden") return v === "shown";
  } catch { /* private mode: the default */ }
  return DEFAULT[m];
}

let shown = kept(mode());
let lastMode = mode();
let over = false;   // the phone's drawer open
const listeners = [], paneListeners = [];
let wasWide = null;

export const sideShown = () => phone.matches ? over : shown;
export function onSide(fn) { listeners.push(fn); }
// The panel beside the page (not the phone's drawer): a view is narrower by its width
const beside = () => !phone.matches && shown;
// Notes' and Inbox's list and what is open side by side
export const viewsWide = () => wideScreen.matches && !beside();
// Told when that changes (the panel, Away or the screen turning): an open message's history step follows (notes.js)
export function onPanes(fn) { paneListeners.push(fn); }

function apply() {
  document.body.classList.toggle("side-hidden", !shown);
  document.body.classList.toggle("side-beside", beside());
  document.body.classList.toggle("one-pane", !viewsWide());
  document.body.classList.toggle("side-over", over);
  for (const fn of listeners) fn(sideShown());
  const wide = viewsWide();
  if (wasWide !== null && wide !== wasWide) for (const fn of paneListeners) fn(wide);
  wasWide = wide;
}

export function toggleSide() {
  if (phone.matches) over = !over;
  else {
    shown = !shown;
    // kept only once the state says where you are: before it, "here" could be a guess the first state undoes
    if (store.state?.presence) {
      try { localStorage.setItem(KEEP[mode()], shown ? "shown" : "hidden"); } catch { /* not kept */ }
    }
  }
  apply();
}

// Away turned (here, by the computer, or the first state saying it): that state's choice
subscribe(() => {
  const m = mode();
  if (m === lastMode) return;
  lastMode = m;
  const was = shown;
  shown = kept(m);
  if (shown !== was) apply();
});

function close() { if (over) { over = false; apply(); } }
scrim.addEventListener("click", close);
addEventListener("keydown", e => { if (e.key === "Escape" && phone.matches) close(); });
// Turned to a wide screen, the drawer's state means nothing there: closed, so it doesn't open over the next phone width
phone.addEventListener("change", () => { over = false; apply(); });
wideScreen.addEventListener("change", apply);
apply();
