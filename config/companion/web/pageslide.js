// A page inside a view comes and goes as an iPhone app's pushed page (#5480), as the views do (viewslide.js): a task's
// page over Tasks' list, a message, a note or a story over its list where they don't stand side by side, Deck's album
// or artist. The list is hidden while the page shows (display: none), so a picture of it stands in: a copy of the
// view's main column as it was (its scrolled boxes where they were), under the page sliding in and moving a third to
// the left; going back the page's picture slides off over the list coming back. Each page keeps the picture of what
// was before it, hidden, so the swipe back (swipe.js) moves the page alone and shows that under it, the way back being
// one step (Before, a swipe on a message slid the whole Inbox off and left it there, out of sight).
import { letGo } from "./keepselection.js";
import { MS, EASE, moves, painted, slideIn, uaSlid, underAt } from "./viewslide.js";

const stacks = new WeakMap();      // a view's main column → [{ g: its copy, scrolls, back }], one for each page deep
const opts = { duration: MS, easing: EASE };

// The copy stands where main is, over it, at its size
function place(g, main) {
  Object.assign(g.style, { position: "absolute", left: `${main.offsetLeft}px`, top: `${main.offsetTop}px`, margin: "0",
                           width: `${main.offsetWidth}px`, height: `${main.offsetHeight}px`, boxSizing: "border-box" });
}

// The view's state that swaps the list for the page (.tk-app.paged, .detail.reading) is a class on an ancestor, which
// the copy has too once the page changes: its boxes as far down as those rules reach keep their looks as they were
const FREEZE_DEPTH = 3;
const FREEZE = ["display", "position", "top", "right", "bottom", "left", "z-index", "width", "height", "min-width",
  "min-height", "max-width", "max-height", "flex-grow", "flex-shrink", "flex-basis", "flex-direction", "flex-wrap",
  "align-items", "justify-content", "gap", "grid-template-columns", "grid-template-rows", "margin-top", "margin-right",
  "margin-bottom", "margin-left", "padding-top", "padding-right", "padding-bottom", "padding-left", "overflow-x",
  "overflow-y", "background-color", "border-top", "border-right", "border-bottom", "border-left", "border-radius",
  "visibility", "opacity"];

// A copy of main as it shows now: nothing in it answers, plays or loads a frame, and no id in it is found in main's
// place; its top boxes keep their looks (FREEZE), and its scrolled boxes their places, put back each time it is shown
// (mount). Out of the page until then, so nothing looking for main's rows finds the copy's
export function snap(main) {
  const g = main.cloneNode(true);
  g.inert = true;
  g.classList.add("vs-ghost");
  g.setAttribute("aria-hidden", "true");
  const scrolls = [];
  const walk = (x, y, depth, path) => {
    if (depth <= FREEZE_DEPTH) {
      const cs = getComputedStyle(x);
      for (const p of FREEZE) y.style.setProperty(p, cs.getPropertyValue(p));
    }
    if (x.scrollTop || x.scrollLeft) scrolls.push([path, x.scrollTop, x.scrollLeft]);
    for (let i = 0; i < x.children.length; i++) walk(x.children[i], y.children[i], depth + 1, [...path, i]);
  };
  walk(main, g, 0, []);
  for (const x of g.querySelectorAll("[id]")) x.removeAttribute("id");
  for (const x of g.querySelectorAll("iframe")) x.remove();
  for (const m of g.querySelectorAll("audio, video")) { m.removeAttribute("autoplay"); m.muted = true; }
  g.style.background = "var(--bg)";
  return { g, scrolls };
}

// The copy shown beside main, where main stands now (none for a page that came to take the list's place by the panes
// changing, not by being opened: pageTo)
function mount(k, main) {
  if (!k.g) return;
  place(k.g, main);
  main.after(k.g);
  scrollsBack(k);
}
export function scrollsBack({ g, scrolls }) {
  for (const [path, top, left] of scrolls) {
    const y = path.reduce((n, i) => n?.children[i], g);
    if (y) { y.scrollTop = top; y.scrollLeft = left; }
  }
}

// The page on top while it moves: over the copy, on the view's ground, its edge's shadow
const lift = (el, on) => Object.assign(el.style, on
  ? { position: "relative", zIndex: "1", background: "var(--bg)", boxShadow: "-12px 0 32px rgba(0, 0, 0, .5)" }
  : { position: "", zIndex: "", background: "", boxShadow: "" });

// Whether main is moving already, or the view it is in (opened over a task from the home's tile: the view's own
// slide says enough)
const busy = main => main.getAnimations().length > 0 || !!main.closest(".swiping");

// A page opened in main: apply() puts it there. back: the step back a swipe on it takes (else the view's own, as its
// ← has: swipe.js). owner: whose page it is, where a view has several kinds (Tasks), so that one closing drops its own
// alone (dropPages); pop: takes the page off, for a step back in the history (taskstep.js); mark:
// what the page lies over, in its owner's words (marks); view: the picture of a view over the whole screen the page was
// opened from, which its Back goes to (viewcover.js)
export function pushPage(main, apply, { back = null, owner = null, pop = null, mark = null, view = null } = {}) {
  letGo();       // what was selected on the page before must not hold this one's words back
  if (!main?.isConnected || !main.offsetWidth) return apply();
  const k = { ...snap(main), back, owner, pop, mark, view };
  apply();
  const stack = stacks.get(main) || [];
  stack.push(k);
  stacks.set(main, stack);
  if (!moves() || busy(main)) return;
  const hide = () => { k.g.getAnimations().forEach(a => a.cancel()); k.g.remove(); lift(main, false); };
  mount(k, main);
  lift(main, true);
  const a = main.animate(slideIn(main), opts);
  painted([k.g.animate([underAt(0), underAt(1)], opts), a]);     // once its first frame shows (viewslide.js)
  a.finished.then(hide, hide);
}

// Back a page in main: apply() puts back what was before. A page the swipe took off (its transform still set), or the
// browser's own swipe back (uaSlid), goes at once, the list already showing in its picture. until: the whole view slides
// off instead (viewcover.js), the page in it as it was till that is over
export function popPage(main, apply, { until = null } = {}) {
  letGo();
  const k = (stacks.get(main) || []).pop();
  if (until) { k?.g?.remove(); return keepLook(main, apply, until); }
  for (const a of main.getAnimations()) a.finish();      // one still coming in is in place first
  if (!main?.isConnected || main.style.transform || !moves() || busy(main) || !main.offsetWidth || uaSlid()) {
    k?.g?.remove();
    apply();
    main.style.transform = main.style.clipPath = "";
    lift(main, false);
    return;
  }
  const out = snap(main);
  k?.g?.remove();
  apply();
  mount(out, main);
  Object.assign(out.g.style, { zIndex: "2", boxShadow: "-12px 0 32px rgba(0, 0, 0, .5)" });
  const gone = () => out.g.remove();
  const a = out.g.animate(slideIn(out.g).reverse(), { ...opts, fill: "forwards" });
  painted([main.animate([underAt(1), underAt(0)], opts), a]);
  a.finished.then(gone, gone);
}

// apply() changes what main shows while the view it is in slides off: till that is over (until) it looks as it did
export function keepLook(main, apply, until) {
  if (!main?.isConnected || !main.offsetWidth || !moves() || main.style.transform) return apply();
  const out = snap(main);
  apply();
  mount(out, main);
  out.g.style.zIndex = "2";
  until.then(() => out.g.remove());
}

// What a swipe on a page left on main, when it wasn't a page that went (popPage) but the view it is in
export function tidy(main) {
  if (!main.style.transform) return;
  main.style.transform = main.style.clipPath = "";
  lift(main, false);
}

// For a page that comes and goes with a render (a message's, a note's, a story's): on says whether one is open, was
// whether one was (the view's own state before apply), swap whether it takes the list's place (not where the two stand
// side by side, which forgets the pictures). Only a page opened or closed slides: one that came to take the list's
// place by the panes changing (the screen turned, the side panel beside it) is a page with no picture under it, so
// the swipe still takes it back one step
export function pageTo(main, on, apply, { swap = true, was = on, back = null } = {}) {
  if (!swap) { dropPages(main); return apply(); }
  if (on !== was) return on ? pushPage(main, apply, { back }) : popPage(main, apply);
  apply();
  if (!on) dropPages(main);
  else if (!depth(main)) stacks.set(main, [{ g: null, scrolls: [], back }]);
}

// The scrolls of what the pages in main lie over, the topmost's first: [[main's own element, its scroll]] (returnscroll.js)
export function scrollsUnder(main) {
  const found = new Map();
  for (const k of [...(stacks.get(main) || [])].reverse()) {
    for (const [path, top] of k.scrolls) {
      const el = path.reduce((n, i) => n?.children[i], main);
      if (el && top && !found.has(el)) found.set(el, top);
    }
  }
  return [...found];
}

export const marks = (main, owner) => (stacks.get(main) || []).filter(k => k.owner === owner).map(k => k.mark);

export const depth = main => (stacks.get(main) || []).length;

// Out of every page at once (another section picked, the view left, the panes side by side): no pictures kept. With an
// owner, out of its pages alone
export function dropPages(main, owner = null) {
  const all = stacks.get(main) || [], stay = owner ? all.filter(k => k.owner !== owner) : [];
  for (const k of all) if (!stay.includes(k)) k.g?.remove();
  if (stay.length) stacks.set(main, stay); else stacks.delete(main);
}

// What shows now, and every page over it, stands on one more page: Tasks' first, which a wide screen has beside the list
// (the screen turned narrow). There is no picture of it, as it never showed
export function underPage(main, k) {
  stacks.set(main, [{ g: null, scrolls: [], ...k }, ...(stacks.get(main) || [])]);
}

// The page on top taken off by its own pop; false when there is none
export function popTop(main) {
  const was = depth(main);
  (stacks.get(main) || []).at(-1)?.pop?.();
  return depth(main) < was;
}

// The swipe back on a page (swipe.js): the deepest page in el moves alone over the picture of what was before it,
// shown under it where main stands now (show(false) takes it out again: the swipe let go short). One opened from a view
// over the whole screen: el moves over that one's picture (whole). null where el shows no page
export function deepPage(el) {
  for (const main of el.querySelectorAll(".af-main:not(.vs-ghost)")) {
    const k = (stacks.get(main) || []).at(-1);
    if (!k || !main.offsetWidth) continue;
    if (k.view?.ready()) return { whole: true, back: k.back, under: [k.view.el], show: on => k.view.show(on) };
    return { els: [main], back: k.back, under: k.g ? [k.g] : [],
             show: on => { if (on) mount(k, main); else k.g?.remove(); lift(main, on); } };
  }
  return null;
}

// Whether a page in el is still sliding (a swipe then waits: its picture would go from under the finger)
export const pageMoving = el => [...el.querySelectorAll(".af-main")].some(m => m.getAnimations().length > 0);
