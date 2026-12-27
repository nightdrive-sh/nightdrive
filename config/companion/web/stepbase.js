// The page's first step in the browser's history, the home's. Every view and what is open in it is a step on top of it
// ({ notes: true }, { app: "tasks", at: 2 } …), and a reload keeps the steps while the views are gone: Back then went to
// one that had nothing to show. So a page that loads on such a step goes back to the first one, once for every view, and
// a reload opens the home; the page's own Reload goes there before it (returnto.js), and opens the views again after it
// with steps of their own.
// Imported before anything else (app.js): its popstate listener is the first, and the views hear nothing of the way.
const WAIT_MS = 1000;       // a step back that never comes: nothing is behind this one
const H = History.prototype;      // the drawer over a view has its own history.back (drawerstep.js)

let walking = null;
addEventListener("popstate", e => {
  if (!walking) return;
  e.stopImmediatePropagation();
  walking(true);
}, true);

// Goes to the first step; returns the steps' states, the first over the home first
export async function toBase() {
  const passed = [];
  while (history.state) {
    passed.unshift(history.state);
    const went = await new Promise(done => {
      const timer = setTimeout(() => done(false), WAIT_MS);
      walking = yes => { clearTimeout(timer); done(yes); };
      H.back.call(history);
    });
    walking = null;
    if (!went) { H.replaceState.call(history, null, ""); break; }
  }
  return passed;
}

// This page's own way there, where it was loaded on a step
export const based = toBase();
