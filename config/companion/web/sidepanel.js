// The side panel (#4201): Dictate and Actions, shown and hidden with the button in the top bar's right corner (app.js),
// so the home's cards and an app's view can have the whole width. Wide (an iPad), it stands beside the left column and
// hiding it is kept (localStorage), as it is a choice about the screen; on a phone (PHONE) it slides in over the page
// from the right and starts closed each time, since one left open would cover the page at the next opening. A tap
// beside it (the scrim) or Escape closes it there.
const KEEP = "companion.side";          // localStorage: "hidden" when hidden on a wide screen
const PHONE = "(max-width: 600px)";     // as app.css's phone width, where it slides over

const phone = matchMedia(PHONE);
const board = document.querySelector(".board");
const scrim = document.createElement("div");
scrim.className = "side-scrim";
board.append(scrim);

let hidden = false;
try { hidden = localStorage.getItem(KEEP) === "hidden"; } catch { /* private mode: shown */ }
let over = false;   // the phone's drawer open
const listeners = [];

export const sideShown = () => phone.matches ? over : !hidden;
export function onSide(fn) { listeners.push(fn); }

function apply() {
  document.body.classList.toggle("side-hidden", hidden);
  document.body.classList.toggle("side-over", over);
  for (const fn of listeners) fn(sideShown());
}

export function toggleSide() {
  if (phone.matches) over = !over;
  else {
    hidden = !hidden;
    try { localStorage.setItem(KEEP, hidden ? "hidden" : ""); } catch { /* not kept */ }
  }
  apply();
}

function close() { if (over) { over = false; apply(); } }
scrim.addEventListener("click", close);
addEventListener("keydown", e => { if (e.key === "Escape" && phone.matches) close(); });
// Turned to a wide screen, the drawer's state means nothing there: closed, so it doesn't open over the next phone width
phone.addEventListener("change", () => { over = false; apply(); });
apply();
