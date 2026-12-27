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

const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let held = false;
export const PHONE = matchMedia("(max-width: 600px)");       // viewhead.css's: where a view hides the top bar too
export const moves = () => !reduced.matches && !held;
// Nothing slides meanwhile: the page put back where it was after its Reload (returnto.js)
export const still = on => { held = on; };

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
// el's slide in, from the right edge into its place. Cut (at()) only where something stands beside it: a clip-path's
// animation runs on the page's own thread, where WebKit may keep the transform animated with it, so the slide waits
// on every frame the new view lays out (#5517); a transform alone runs beside the page. Nothing is beside a phone's
// view, though the column's (Tasks, Sessions) ends at the page's padding: cut there too, the clip lagging the transform
// in WebKit showed a dark strip of the view sliding the other way. Uncut, it starts past the screen's right edge
export function slideIn(el) {
  const m = getComputedStyle(el).transform;
  const r = el.getBoundingClientRect(), dx = m === "none" ? 0 : new DOMMatrix(m).m41;
  const screen = document.documentElement.clientWidth;
  if (!PHONE.matches && r.right - dx < screen - 1) return [at("100%"), at(0)];
  return [{ transform: `translateX(${Math.max(r.width, screen - (r.left - dx)).toFixed(1)}px)` }, { transform: "none" }];
}
// Animations made paused at their first frame play together once that frame has been painted. A new view's first frame
// (its rows laid out, pictures decoded) can take a long while, and an animation's clock starts with the frame it is
// made in: the slide was first seen where it had got to by then, near its end, as if it began in the middle of the
// screen (#5517). One held (a test's), finished or cancelled meanwhile is left as it is
export function painted(anims) {
  for (const a of anims) a.pause();
  requestAnimationFrame(() => requestAnimationFrame(() => {
    for (const a of anims) if (a.playState === "paused" && !a.currentTime) a.play();
  }));
  return anims;
}

// The browser's own swipe back (WKWebView's in the app, where the page's own is off, swipe.js; Safari's in a tab) has
// already slid the view off over its picture of what was under when its step back comes: sliding it off again was a
// second slide of the same (#5517). Such a step back closes at once: the popstate says so (hasUAVisualTransition) or,
// where WebKit doesn't, a touch from the screen's left edge that the browser took (touchcancel) came before it
const UA_EDGE_PX = 24;          // the system's edge gesture starts this close to the left edge
const UA_TOUCH_MS = 10000;      // ... and its finger may stay down this long
const UA_CLOSE_MS = 100;        // the views close within this of their popstate (some a turn after it: inbox.js)
let edge = false, edgeAt = -Infinity, uaAt = -Infinity;
const quiet = { capture: true, passive: true };
addEventListener("touchstart", e => {
  edge = e.touches.length === 1 && e.touches[0].clientX < UA_EDGE_PX;
  edgeAt = -Infinity;
}, quiet);
addEventListener("touchend", () => { edge = false; }, quiet);
addEventListener("touchcancel", () => { if (edge) edgeAt = performance.now(); edge = false; }, quiet);
// capture, and made before the views' own listeners (this module is imported before theirs run): it has its say first
addEventListener("popstate", e => {
  if (e.hasUAVisualTransition || performance.now() - edgeAt < UA_TOUCH_MS) uaAt = performance.now();
  edgeAt = -Infinity;
}, true);
export const uaSlid = () => performance.now() - uaAt < UA_CLOSE_MS;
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
  const all = els.map(el => el.animate(slideIn(el), opts));
  painted([...all, ...list(under).map(u => u.animate([underAt(0), underAt(1)], opts))]);
  // not one leaving meanwhile (← right after opening): pop() holds it .swiping and inert till it has gone
  return Promise.all(all.map(done)).then(() => {
    for (const el of els) if (owner.get(el) === op) el.classList.remove("swiping");
  });
}

// Slides els off to the right, under coming back; then() once they are gone (at once if nothing moves). A view the
// swipe already took off (its transform still set, swipe.js), or the browser's own (uaSlid; now: said by the caller), goes
// at once
export function pop(els, under, then = () => {}, now = false) {
  els = list(els);
  if (!moves() || !els.length || now || uaSlid() || els.some(el => !el.isConnected || el.style.transform)) {
    for (const x of [...els, ...list(under)]) for (const a of x.getAnimations()) a.finish();
    then();
    return;
  }
  // one still coming in is in place first: the two would fight over its transform
  for (const x of [...els, ...list(under)]) for (const a of x.getAnimations()) a.finish();
  const op = own(els);
  for (const el of els) { el.classList.add("swiping"); el.inert = true; }
  const all = els.map(el => el.animate(slideIn(el).reverse(), { ...opts, fill: "forwards" }));
  painted([...all, ...list(under).map(u => u.animate([underAt(1), underAt(0)], opts))]);
  Promise.all(all.map(done)).then(() => {
    then();      // hidden or removed first: no frame back in its place once the animation lets go
    for (const a of all) a.cancel();
    for (const el of els) if (owner.get(el) === op) { el.classList.remove("swiping"); el.inert = false; }
  });
}

// A view over the whole screen opened: in over what it covers. over: the one it takes the place of, closed already
// (leave() with under), which goes once it is covered
export function enter(el, over = null) {
  if (!over) return push(el, below(el));
  return push(el, over).then(() => over.remove());
}

// A view over the whole screen closed: off to the right, then out of the page. Marked .leaving at once, so nothing
// takes it for the view on top while it goes (viewbar.js's ←, the next view's below()); under: it stays till what comes has slid in over it, as does one held for that
// (.covered, viewcover.js, #6135): going forward nothing goes off to the right
export function leave(el, { under: stay = false } = {}) {
  if (!el?.isConnected) return;
  if (stay || el.classList.contains("covered")) { el.classList.add("leaving"); el.inert = true; return; }
  const under = below(el);
  el.classList.add("leaving");
  pop(el, under, () => el.remove());
}

// Whether el is moving (a press then isn't the swipe's: swipe.js)
export const moving = el => el.getAnimations().length > 0;
