// Views come and go as an iPhone app's pages do (#5480), so the page feels like the other apps on the device: a view
// opened slides in from the right edge over what it covers, which moves a third of its width to the left and dims a
// little behind it; ← slides it off to the right again while what was under comes back the same way, and the swipe
// back (swipe.js) moves both with the finger. Every view does it: the apps in the page's column (Tasks, Sessions:
// home.js), and those over the whole screen (.detail: a session's, Inbox, Notes, Deck, Ask Claude, Studio, Reader,
// Forge), which leave() rather than remove themselves. Web Animations, which leave no style behind once done. Nothing
// moves with Reduce motion.
export const MS = 500;
export const EASE = "cubic-bezier(.32, .72, 0, 1)";   // iOS's: off quickly, a long soft landing (felt ~350 ms)
const BACK = 0.33;                                    // how far what is under moves to the left, of its own width
const DIM = 0.8;                                      // ... and its opacity there, the dark ground showing through

const still = matchMedia("(prefers-reduced-motion: reduce)");
export const PHONE = matchMedia("(max-width: 600px)");       // viewhead.css's: where a view hides the top bar too
export const moves = () => !still.matches;

// What is under at p: 0 in its place, 1 covered by the view on top
export const underAt = p => ({ transform: p ? `translateX(${(-BACK * 100 * p).toFixed(2)}%)` : "none",
                               opacity: String(1 - (1 - DIM) * p) });

// What a view over the whole screen (.detail) covers: the one under it, else the page. On a phone the whole page with
// its top bar; wider the column only, as the view starts under the bar and beside the side panel there (viewbar.css)
export function below(el) {
  const views = [...document.querySelectorAll("body > .detail:not(.leaving)")];
  const i = views.indexOf(el);
  const under = (i < 0 ? views : views.slice(0, i)).filter(v => v !== el).at(-1);
  return under || document.querySelector(PHONE.matches ? ".app" : ".left");
}

const opts = { duration: MS, easing: EASE };
// A view at x px (or %) from its place, cut at where its right edge will be: it never draws over what is beside it (an
// iPad's side panel, which a view ends at, viewbar.css). Its shadow and what hangs below it still show
export const at = x => ({ transform: x ? `translateX(${x})` : "none", clipPath: `inset(-60px ${x || 0} -100vh -60px)` });
const IN = [at("100%"), at(0)];
const done = a => a.finished.then(() => {}, () => {});     // cancelled counts as over too
const list = x => (Array.isArray(x) ? x : [x]).filter(Boolean);
// The slide each element is in now: one ending after another began on it (a view opened again while it went) lets go
// of its own animations only, and leaves its classes to the new one
const owner = new WeakMap();
const own = els => { const op = {}; for (const el of els) owner.set(el, op); return op; };

// Slides els in over under (each one element or several). While they move els are .swiping: their edge's shadow, and
// in the column the home kept under them (home.css). Returns a promise for its end; nothing moves (and it resolves at
// once) with Reduce motion
export function push(els, under) {
  els = list(els);
  if (!moves() || !els.length) return Promise.resolve();
  const op = own(els);
  for (const el of els) { el.classList.add("swiping"); el.inert = false; }
  for (const u of list(under)) u.animate([underAt(0), underAt(1)], opts);
  const all = els.map(el => el.animate(IN, opts));
  // not one leaving meanwhile (← right after opening): pop() holds it .swiping and inert till it has gone
  return Promise.all(all.map(done)).then(() => {
    for (const el of els) if (owner.get(el) === op) el.classList.remove("swiping");
  });
}

// Slides els off to the right, under coming back; then() once they are gone (at once if nothing moves). A view the
// swipe already took off (its transform still set, swipe.js) goes at once
export function pop(els, under, then = () => {}) {
  els = list(els);
  if (!moves() || !els.length || els.some(el => !el.isConnected || el.style.transform)) { then(); return; }
  // one still coming in is in place first: the two would fight over its transform
  for (const x of [...els, ...list(under)]) for (const a of x.getAnimations()) a.finish();
  const op = own(els);
  for (const el of els) { el.classList.add("swiping"); el.inert = true; }
  for (const u of list(under)) u.animate([underAt(1), underAt(0)], opts);
  const all = els.map(el => el.animate([...IN].reverse(), { ...opts, fill: "forwards" }));
  Promise.all(all.map(done)).then(() => {
    then();      // hidden or removed first: no frame back in its place once the animation lets go
    for (const a of all) a.cancel();
    for (const el of els) if (owner.get(el) === op) { el.classList.remove("swiping"); el.inert = false; }
  });
}

// A view over the whole screen opened: in over what it covers
export function enter(el) {
  return push(el, below(el));
}

// A view over the whole screen closed: off to the right, then out of the page. Marked .leaving at once, so nothing
// takes it for the view on top while it goes (viewbar.js's ←, the next view's below()); now: gone without a slide (a
// view replaced by the next one, detail.js)
export function leave(el, { now = false } = {}) {
  if (!el?.isConnected) return;
  const under = below(el);
  el.classList.add("leaving");
  if (now) return el.remove();
  pop(el, under, () => el.remove());
}

// Whether el is moving (a press then isn't the swipe's: swipe.js)
export const moving = el => el.getAnimations().length > 0;
