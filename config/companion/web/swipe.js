// Back with a swipe from the left edge, as an iPhone app has it: the session's view (detail.js), or an app's view to the
// home's cards (home.js), follows the finger and goes back when let go past the middle or flicked; short of that it
// slides back. What it covers moves with it as on iOS (viewslide.js, #5480): from a third to the left, dimmed, into
// its place as the view goes. On a page inside the view (a message over Inbox's list, a task's page, Deck's album:
// pageslide.js) the page alone moves, over the picture of what was before it, and goes back one step. Made here
// because Safari's own
// edge gesture does nothing in the app added to the home screen; in a Safari tab (navigator.standalone false) the
// page leaves the edge to Safari, whose gesture goes back in the history (detail.js pushes a step for the view).
// It stays out of the way of the rest: only a press that starts at the edge, moves sideways before it moves down or
// up (the log scrolls), and moves soon (a held press selects text) counts; one on a button (Answer held) never does.
import { at, below, moving, push, underAt } from "./viewslide.js";
import { deepPage, pageMoving } from "./pageslide.js";

const EDGE_PX = 12;          // a press in the view's left padding (16 px, or the safe area's) or this far past it
const DECIDE_PX = 10;        // moved this far, it is a swipe (sideways) or not (down or up)
const HOLD_MS = 400;         // still before this long: a hold, not a swipe (the text's selection is iOS's)
const FLICK = 0.5;           // px/ms to the right at let go: a flick, back however far it came
const FLICK_MIN_PX = 40;     // ... once it has come this far
const SLIDE_MS = 220;
const SKIP = "button, a, input, textarea, select, [contenteditable]";

export const swipeOn = navigator.standalone !== false;

// A view whose swipe back took a step inside it rather than closing it (one it didn't know as a page: pageslide.js)
// comes back into sight, rather than staying open off the screen. Looked at once its step back is through (popstate)
function stayed(el) {
  let done = false;
  const look = () => {
    if (done) return;
    done = true;
    if (!el.isConnected || el.classList.contains("leaving") || !el.style.transform) return;
    el.style.transform = el.style.clipPath = "";
    push(el, null);
  };
  addEventListener("popstate", () => setTimeout(look, 0), { once: true });
  setTimeout(look, 1000);
}

// el slides; back() runs once it has gone (the caller closes the view). from: the element whose left edge the press
// starts at and that hears it (an app's view in the page's column starts at the body's edge, home.js); when(e): whether
// this press is the swipe's at all (not one in a view open over it); start(): the swipe has begun, el is .swiping (the
// home puts its scroll back under it, home.js); also(): more that slides with el (Sessions' head on a phone);
// under(): what el covers, moving in from the left as it goes (a view over the whole screen: what viewslide.js's
// below() says); page(): what in el, or el over another picture, moves instead (pageslide.js deepPage)
export function edgeSwipe(el, back, { from = el, when = () => true, start = () => {}, also = () => [],
                                      under = () => el.classList.contains("detail") ? below(el) : null,
                                      page: deep = () => deepPage(el) } = {}) {
  if (!swipeOn) return;
  let t = null;    // { x, y, at, on, pts: [[x, at]] } while a press is followed
  const all = (f, x) => { for (const e of x) f(e); };
  const move = x => {
    const s = at(`${x}px`);
    all(e => { e.style.transform = x ? s.transform : ""; e.style.clipPath = s.clipPath; }, t2.els);
    const p = 1 - Math.min(1, x / Math.max(1, t2.els[0].clientWidth));
    all(u => Object.assign(u.style, underAt(p)), t2.under);
  };
  let t2 = { els: [], under: [] };      // what the last swipe moves ({ els, under, back, show }), to the end of its slide
  const slide = (x, then) => {
    const tr = `${SLIDE_MS}ms cubic-bezier(.2, .7, .3, 1)`;
    all(e => { e.style.transition = `transform ${tr}, clip-path ${tr}`; }, t2.els);
    all(u => { u.style.transition = `transform ${tr}, opacity ${tr}`; }, t2.under);
    move(x);
    const s = t2;
    setTimeout(() => {
      // back in place it is cut no more; gone, it stays cut till its view closes (an iPad's side panel beside it)
      all(e => { e.style.transition = ""; e.classList.remove("swiping"); if (!x) e.style.clipPath = ""; }, s.els);
      // what was under is in its place again (gone back), or covered once more (stayed): its own style either way
      all(u => { u.style.transition = u.style.transform = u.style.opacity = u.style.clipPath = ""; }, s.under);
      if (!x) s.show?.(false);
      then?.(s.back || back);
    }, SLIDE_MS);
  };
  from.addEventListener("touchstart", e => {
    t = null;
    // not while it, a page in it or the last swipe's slide still moves: the picture under it would go from under the finger
    if (e.touches.length !== 1 || el.style.transition || t2.els.some(x => x.style.transition) || moving(el) ||
        pageMoving(el) || !when(e)) return;
    const p = e.touches[0];
    const edge = from.getBoundingClientRect().left + parseFloat(getComputedStyle(from).paddingLeft) + EDGE_PX;
    if (p.clientX > edge || e.target.closest(SKIP)) return;
    t = { x: p.clientX, y: p.clientY, at: e.timeStamp, on: false, pts: [] };
  }, { passive: true });
  from.addEventListener("touchmove", e => {
    if (!t) return;
    const p = e.touches[0], dx = p.clientX - t.x, dy = p.clientY - t.y;
    if (!t.on) {
      if (Math.hypot(dx, dy) < DECIDE_PX) return;
      const selected = !!getSelection()?.toString();
      if (dx <= Math.abs(dy) || e.timeStamp - t.at > HOLD_MS || selected) { t = null; return; }
      t.on = true;
      const page = deep(), u = page ? [] : under(), els = [el, ...also()].filter(Boolean);
      t2 = !page ? { els, under: (Array.isArray(u) ? u : [u]).filter(Boolean) } : page.whole ? { ...page, els } : page;
      page?.show(true);
      if (!page || page.whole) all(e => e.classList.add("swiping"), t2.els);
      start();
    }
    e.preventDefault();       // not the log's scroll under it, nor a selection
    t.pts.push([p.clientX, e.timeStamp]);
    if (t.pts.length > 5) t.pts.shift();
    move(Math.max(0, dx));
  }, { passive: false });
  const end = e => {
    const s = t;
    t = null;
    if (!s?.on) return;
    const x = (s.pts.at(-1)?.[0] ?? s.x) - s.x;
    const [x0, t0] = s.pts[0] || [s.x, s.at];
    const v = (s.pts.at(-1)?.[0] - x0) / Math.max(1, (s.pts.at(-1)?.[1] ?? t0) - t0);
    const w = t2.els[0].clientWidth;
    const away = e.type === "touchend" && (x > w / 2 || (v > FLICK && x > FLICK_MIN_PX));
    if (away) slide(w, go => { go(); if (!t2.show) stayed(el); }); else slide(0);
  };
  from.addEventListener("touchend", end);
  from.addEventListener("touchcancel", end);
}
