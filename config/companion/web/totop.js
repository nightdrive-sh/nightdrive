// A tap at the screen's very top (the status bar) brings what is in view to its start, as in iOS's own apps (#5971).
// iOS does it by itself only for the web view's own scroll, and this page has none: every view scrolls in a box of its
// own. So the app catches the tap and fires `nightdrive-top` on the window (protocol.md › The app), with x, the tap's
// place across the page in px, or null when iOS didn't tell it. A browser tells the page nothing of such a tap.
// The one place that finds the box to scroll, for every view: a new one needs nothing of its own for it.
import { moves } from "./viewslide.js";

const GLIDE_MS = 320;
const GLIDE_VIEWS = 2;     // glides at most this many views, a longer way is jumped first, as toend.js's ↓
const OWN = ["touchstart", "pointerdown", "wheel"];       // the user's own scroll wins over the glide
const LOOKS = [0.1, 0.3, 0.5, 0.7, 0.9];     // where a box is looked at, of its width and height

const scrolls = el => el.scrollHeight > el.clientHeight + 1 && el.clientHeight > 0
  && /^(auto|scroll)$/.test(getComputedStyle(el).overflowY);

// The part of el on the screen, or null
function onScreen(el) {
  const r = el.getBoundingClientRect();
  const left = Math.max(0, r.left), right = Math.min(innerWidth, r.right);
  const top = Math.max(0, r.top), bottom = Math.min(innerHeight, r.bottom);
  return right > left && bottom > top ? { left, right, top, bottom, area: (right - left) * (bottom - top) } : null;
}

// In view: a finger on it somewhere would reach it. Under a sheet, a panel's shade or another view it would not, so
// those scroll themselves and never the page behind them, with no list of them here
const seen = (el, r) => LOOKS.some(fy => LOOKS.some(fx =>
  el.contains(document.elementFromPoint(r.left + (r.right - r.left) * fx, r.top + (r.bottom - r.top) * fy))));

// The box a tap at x scrolls: the column under it, else (x not known, or nothing there scrolls) the main one, where the
// largest box is; in a column the topmost, the nearest to the tap as in iOS (a conversation, not the question's card
// under it, which can be the larger). A box inside another (a long command on a card, a text field) isn't the page: the
// outer one is taken
export function scrollerAt(x = null) {
  const found = [];
  for (const el of document.body.querySelectorAll("*")) {       // in the page's order: an outer box before its inner ones
    if (!scrolls(el) || found.some(f => f.el.contains(el))) continue;
    const r = onScreen(el);
    if (r && seen(el, r)) found.push({ el, r });
  }
  const over = (f, at) => at >= f.r.left && at < f.r.right;
  if (x === null || !found.some(f => over(f, x))) {
    const main = found.sort((a, b) => b.r.area - a.r.area)[0];
    if (!main) return null;
    x = (main.r.left + main.r.right) / 2;
  }
  return found.filter(f => over(f, x)).sort((a, b) => a.r.top - b.r.top)[0].el;
}

let stop = () => {};       // ends the glide on its way

// Only the scroll moves: no focus, selection or press. A conversation goes to its start too, though it opens at its
// end: the tap asks for the start everywhere, reading back is what it is for there, and the ↓ (toend.js) that comes
// with the scroll is the way back to the newest
export function toTop(x = null) {
  stop();
  const box = scrollerAt(x);
  if (!box || box.scrollTop <= 0) return;
  if (!moves()) { box.scrollTop = 0; return; }
  const from = Math.min(box.scrollTop, box.clientHeight * GLIDE_VIEWS), t0 = performance.now();
  box.scrollTop = from;
  let frame = 0;
  stop = () => { cancelAnimationFrame(frame); for (const ev of OWN) box.removeEventListener(ev, stop); stop = () => {}; };
  for (const ev of OWN) box.addEventListener(ev, stop, { passive: true });
  // Set from the glide's own place each frame, not from the box's: a list drawn anew meanwhile puts its place back
  const step = now => {
    const k = Math.min(1, Math.max(0, now - t0) / GLIDE_MS);
    box.scrollTop = from * (1 - k) ** 3;
    if (k < 1) frame = requestAnimationFrame(step);
    else stop();
  };
  frame = requestAnimationFrame(step);
}

addEventListener("nightdrive-top", e => toTop(Number.isFinite(e.detail?.x) ? e.detail.x : null));
