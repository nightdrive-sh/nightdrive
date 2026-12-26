// A scrolled list's place while its rows are written anew (#5890): on an iPhone the home, Reader's list and others jumped
// up by themselves, scrolled down. WebKit lays an element's new words out as no height at first, when something around
// it is laid out with them (the top bar, drawn on every state), and takes the scroll up to what that shorter list has:
// hundreds of px, with the list as high after as before. So the scroll is put back once the layout is done, by what was
// in view: a row that came or went above doesn't move what you read either.
// Every view that writes a scroller's content, or a part in one, does it with rewrite(), never innerHTML alone.

import { holds } from "./keepselection.js";

const ROWS = "[data-id], [data-uid]";      // a list's rows, known again in the new ones by their id
const idOf = el => el.dataset.uid || el.dataset.id;

// The rows in view in box and below, each with its place: the first of them still there after says how far it moved
function places(box, rows) {
  const edge = box.getBoundingClientRect().top, out = [];
  for (const el of rows) {
    const r = el.getBoundingClientRect();
    if (r.height && r.bottom > edge) out.push([el, r.top - edge]);
  }
  return out;
}

// box scrolled so that the first of were that is still there is where it was; top: the scroll it had, with none of them.
// find(el): the element that is it now, if any. Only the browser's own scroll limits it (a list too short: its end)
function putBack(box, were, top, find) {
  if (box.scrollHeight <= box.clientHeight) return;       // (scrollHeight lays the page out: the scroll is taken up here)
  for (const [el, at] of were) {
    const now = find(el);
    if (!now?.getClientRects().length) continue;
    const moved = now.getBoundingClientRect().top - box.getBoundingClientRect().top - at;
    if (Math.abs(moved) >= 1) box.scrollTop += moved;
    return;
  }
  if (box.scrollTop < top) box.scrollTop = top;
}

// el.innerHTML = html, with el's scroll and that of what it is in where they were. At its top a list stays at its top.
// While something in it is selected it waits, and is written once that is let go (keepselection.js)
export function rewrite(el, html) {
  if (holds(el, () => rewrite(el, html))) return;
  const were = [];
  for (let s = el; s; s = s.parentElement) {
    if (s.scrollTop > 0) were.push([s, s.scrollTop, s === el ? places(s, s.querySelectorAll(ROWS)) : []]);
  }
  el.innerHTML = html;
  if (!were.length) return;
  const now = new Map();
  for (const row of el.querySelectorAll(ROWS)) if (!now.has(idOf(row))) now.set(idOf(row), row);
  for (const [s, top, rows] of were) putBack(s, rows, top, row => now.get(idOf(row)));
}

// The home's (home.js): its tiles are drawn part by part, so the whole draw is one. At its end the end is what is kept
// instead: rows that come or go in a tile above moved it out of sight, or left the home up where a shorter one had ended.
const END_PX = 40;         // as toend.js: this close to the end is at it

// Returns keep(draw): runs draw with the home's place kept. held(): a finger moves its tiles, and the scroll is that's
export function keepPlace(box, held = () => false) {
  const gap = () => box.scrollHeight - box.clientHeight - box.scrollTop;
  // How far from the end the home was when last scrolled or drawn, while at its end; null further up, and in a home hardly
  // longer than the screen while nearer its top. (Less than none while iOS stretches past the end)
  let end = null;
  const look = () => { const g = gap(); end = g < END_PX && g < box.scrollTop ? Math.max(0, g) : null; };
  const toEnd = () => { if (Math.abs(gap() - end) >= 1 && gap() >= 0) box.scrollTop += gap() - end; };
  // hidden under an app's view it has no place to keep: home.js has it (kept)
  const hidden = () => !box.clientHeight;

  box.addEventListener("scroll", () => { if (!hidden()) look(); }, { passive: true });
  // the home itself shorter: the new version's pill over the bar
  new ResizeObserver(() => { if (!hidden() && !held() && end !== null) toEnd(); }).observe(box);

  return draw => {
    if (hidden()) return draw();
    look();
    const top = box.scrollTop, were = top > 0 ? places(box, box.children) : [];
    draw();
    if (hidden()) return;
    if (end !== null) toEnd();
    else if (top > 0 && gap() >= 0) putBack(box, were, top, el => el.isConnected ? el : null);
  };
}
