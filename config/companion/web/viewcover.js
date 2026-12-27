// The view in the page's column (Tasks, Sessions) opened from one over the whole screen (a session's, Inbox, Today), and
// back to it (#6135). Forward, the one it was opened from lies under it: it moves a third to the left, dimmed, as the
// column slides in over it, and goes only then. Before, it was closed as Back closes it, off to the right, while the new
// one came from there. Back, it is opened again first, under the column, which slides off it. Such a view is .covered
// meanwhile (viewcover.css): under the column, the home hidden. Which steps the history takes is home.js's.
import { scrollsBack, snap, tidy } from "./pageslide.js";
import { leave, moves, pop, push } from "./viewslide.js";

const open = () => [...document.querySelectorAll("body > .detail:not(.leaving)")];
const covered = () => [...document.querySelectorAll("body > .detail.covered:not(.vs-ghost)")];

// A picture of the view covered, for the swipe back to move the column over (swipe.js): the view itself is gone by then,
// and opened anew once the swipe has let go. Taken as the slide ends, not in the tap's own frame
const picture = () => ({
  k: null, w: 0, h: 0,
  take(view) {
    this.k = snap(view);
    this.k.g.classList.add("covered", "leaving");
    this.w = innerWidth; this.h = innerHeight;
  },
  // none yet, or of a screen turned since
  ready() { return !!this.k && this.w === innerWidth && this.h === innerHeight; },
  // top: over the column, as the browser's own swipe has slid that off already
  show(on, top = false) {
    if (!on) return this.k?.g.remove();
    this.k.g.style.zIndex = top ? "9" : "0";
    document.body.append(this.k.g);
    scrollsBack(this.k);
  },
  get el() { return this.k?.g; },
});

let pic = null;       // the picture of what the last hold() keeps, until its slide has it

// What shows now is to be covered: the views over the page stay in sight though they close (viewslide.js leave), until
// coverWith() has slid the column over them. Returns their picture to be, null with none open
export function hold() {
  const views = open();
  if (!views.length) return null;
  for (const v of views) v.classList.add("covered");
  return pic ??= picture();
}

// Nothing came over them after all: what closed meanwhile goes as Back takes it, the rest stay
export function letGo() {
  pic = null;
  for (const v of covered()) {
    v.classList.remove("covered");
    if (v.classList.contains("leaving")) { v.classList.remove("leaving"); leave(v); }
  }
}

// Slides els (the column's view) in over what hold() keeps and any view still open. Returns their picture, null when
// there is none and nothing slid
export function coverWith(els) {
  const mine = hold() || (covered().length ? pic ??= picture() : null);
  if (!mine) return null;
  const views = covered(), top = views.at(-1);
  pic = null;
  push(els, top).then(() => {
    if (top.isConnected) mine.take(top);
    // one that its owner didn't close stays over the page, as it is still open
    for (const v of views) v.classList.contains("leaving") ? v.remove() : v.classList.remove("covered");
  });
  return mine;
}

// Slides els off the views open now, which were just put there under them. done() once they are off, before the column
// shows again; now: without a slide, as a finger or the browser has taken them off. false: no view is open
export function uncover(els, done, now = false) {
  const views = open();
  if (!views.length) return false;
  for (const v of views) v.classList.add("covered");
  pop(els, views.at(-1), () => { 
    // (← in it already, as it came: gone too)
    for (const v of views) { v.classList.remove("covered"); if (v.classList.contains("leaving")) v.remove(); }
    done();
  }, now);
  return true;
}

const mains = els => els.flatMap(e => [...e.querySelectorAll(".af-main:not(.vs-ghost)")]);
// Whether a finger has taken them, or a page in them, off already (swipe.js)
export const swiped = els => [...els, ...mains(els)].some(e => e.style.transform);
// ... and what it left on them gone
export function cleared(els) {
  for (const e of els) { e.classList.remove("swiping"); e.style.transform = e.style.clipPath = ""; }
  for (const m of mains(els)) tidy(m);
}

// One view of the column in another's place (a run's tile in Sessions' snapshot opens Tasks): over pictures of the one
// before, as the two don't show at once. change() puts the new one there and returns its elements
export function coverColumn(was, change) {
  if (!moves()) return void change();
  const left = was[0]?.parentElement, kept = was.map(e => {
    const k = snap(e);
    Object.assign(k.g.style, { position: "absolute", left: `${e.offsetLeft}px`, top: `${e.offsetTop}px`, margin: "0", zIndex: "0" });
    k.g.classList.add("covered");
    return k;
  });
  const els = change();
  for (const k of kept) { left.append(k.g); scrollsBack(k); }
  push(els, kept.map(k => k.g)).then(() => { for (const k of kept) k.g.remove(); });
}
