// The home's tiles put in an order of your own, as an iPhone's apps are (#5945): hold one (HOLD_MS) and they wiggle, the
// held one is up under the finger; drag it and the others make room as it goes. Another is lifted with a short hold, as
// a quick move still scrolls. Done in the top bar (app.js), a tap beside the tiles or Escape ends it; until then a tap
// opens nothing. A tile stays among its own kind: Tasks and Today, whose row fills the screen, over the low ones.
// While one is up the places are the CSS `order` alone: the tile under the finger moved in the page would lose its touch.
// Let go, the home draws them so for good (home.js).
import { moves } from "./viewslide.js";

const HOLD_MS = 500;         // iOS's long press
const LIFT_MS = 160;         // ... and once they wiggle
const SLOP_PX = 10;          // moved this far before that, it is a scroll (or a swipe)
const EDGE_PX = 72;          // this near the home's top or bottom edge a drag scrolls it
const EDGE_SPEED = 12;       // px a frame at the very edge
const FLIP = { duration: 280, easing: "cubic-bezier(.2, .8, .2, 1)" };
const GHOST_MS = 350;        // the click a mouse's let go leaves

let box, home;               // home.js's own: arrange() says
let on = false;
let press = null;            // a finger down, not yet a hold: { id, x, y, el, timer }
let drag = null;             // the tile that is up (lift)
let droppedAt = -Infinity;
const listeners = [];
const slides = new WeakMap();      // a tile's move to its new place, under way

export const editing = () => on;
// While a finger is on a tile the home isn't drawn: the part pressed must stay in the page for its touch to be heard
export const holding = () => !!(press || drag);
export function onEditing(fn) { listeners.push(fn); }

function set(to) {
  if (on === to) return;
  on = to;
  document.body.classList.toggle("arranging", on);
  for (const fn of listeners) fn(on);
}

const tiles = () => [...box.children];
const tileOf = id => box.querySelector(`[data-tile="${id}"]`);
const place = el => ({ x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight });
// How far a slide has a tile from its place now
function offset(el) {
  const [x, y = 0] = getComputedStyle(el).translate.split(" ").map(parseFloat);
  return { x: x || 0, y };
}

function lay(list) {
  home.place(list);
  list.forEach((t, i) => { tileOf(t.id).style.order = i; });
}

function slide(el, dx, dy) {
  slides.get(el)?.cancel();
  if (!moves() || Math.hypot(dx, dy) < 1) return null;
  const a = el.animate([{ translate: `${dx}px ${dy}px` }, { translate: "0px 0px" }], FLIP);
  slides.set(el, a);
  return a;
}

// change() moves the tiles to other places, and all but the one that is up slide there from where they are
function slideAll(change, but) {
  const were = new Map(tiles().filter(el => el !== but).map(el => {
    const p = place(el), o = offset(el);
    return [el, { x: p.x + o.x, y: p.y + o.y }];
  }));
  change();
  for (const [el, w] of were) { const p = place(el); slide(el, w.x - p.x, w.y - p.y); }
}

// The place each spot among its own kind would give the tile: found by laying the home out so, once, as a tile's width
// goes by its spot (home.js) and a phone's Now playing takes a whole row
function spotsOf(t, list) {
  const kin = list.filter(o => o.size === t.size), rest = list.filter(o => o !== t), top = box.scrollTop;
  const spots = kin.map((_, i) => {
    const others = kin.filter(o => o !== t), next = others[i];
    const at = next ? rest.indexOf(next) : others.length ? rest.indexOf(others.at(-1)) + 1 : list.indexOf(t);
    const order = rest.toSpliced ? rest.toSpliced(at, 0, t) : [...rest.slice(0, at), t, ...rest.slice(at)];
    lay(order);
    return { order, ...place(tileOf(t.id)) };
  });
  lay(list);
  box.scrollTop = top;
  return { spots, at: kin.indexOf(t) };
}

function lift() {
  const { id, x, y, el } = press;
  press = null;
  const list = home.list(), t = list.find(o => o.id === el.dataset.tile);
  if (!t || !el.isConnected) return home.released();
  // where the places are on the screen: the middle stays put however the wiggle turns the tile
  const o = offset(el), r = el.getBoundingClientRect(), p = place(el);
  const left = (r.left + r.right) / 2 - o.x - p.w / 2, top = (r.top + r.bottom) / 2 - o.y - p.h / 2;
  drag = { id, el, t, x, y, fx: (x - left - o.x) / p.w, fy: (y - top - o.y) / p.h,
           ox: left - p.x, oy: top - p.y + box.scrollTop, ...spotsOf(t, list), frame: 0,
           most: box.scrollHeight - box.clientHeight };       // its scroll's end, which the tile hung past it would move on
  slides.get(el)?.cancel();
  set(true);
  el.classList.add("lifted");
  try { el.setPointerCapture(id); } catch { /* the finger is already up: its pointerup is on its way */ }
  navigator.vibrate?.(10);           // Android's; the iOS app has no haptics for the page yet
  follow();
  drag.frame = requestAnimationFrame(scrollOn);
}

// The tile that is up under the finger, where it was taken hold of
function follow() {
  const d = drag, s = d.spots[d.at], left = d.ox + s.x, top = d.oy - box.scrollTop + s.y;
  d.el.style.translate = `${d.x - d.fx * s.w - left}px ${d.y - d.fy * s.h - top}px`;
}

// The spot nearest the finger. The one it has stays while the finger is over it: spots of different widths overlap, and
// it would go back and forth between two
function nearest() {
  const d = drag, x = d.x - d.ox, y = d.y - d.oy + box.scrollTop;
  const far = s => Math.hypot(Math.max(s.x - x, 0, x - s.x - s.w), Math.max(s.y - y, 0, y - s.y - s.h));
  const mid = s => Math.hypot(s.x + s.w / 2 - x, s.y + s.h / 2 - y);
  let best = d.at;
  d.spots.forEach((s, i) => {
    const b = d.spots[best], by = far(s) - far(b);
    if (by < -0.5 || (best !== d.at && by < 0.5 && mid(s) < mid(b) - 0.5)) best = i;
  });
  return best;
}

function move() {
  const to = nearest();
  if (to !== drag.at) {
    drag.at = to;
    slideAll(() => lay(drag.spots[to].order), drag.el);
  }
  follow();
}

// Held near the home's top or bottom edge, the home scrolls under the tile
function scrollOn() {
  if (!drag) return;
  const r = box.getBoundingClientRect(), was = box.scrollTop;
  const up = Math.min(1, (r.top + EDGE_PX - drag.y) / EDGE_PX), down = Math.min(1, (drag.y - r.bottom + EDGE_PX) / EDGE_PX);
  if (up > 0) box.scrollTop -= Math.ceil(up * EDGE_SPEED);
  else if (down > 0) box.scrollTop = Math.min(drag.most, box.scrollTop + Math.ceil(down * EDGE_SPEED));
  if (box.scrollTop !== was) move();
  drag.frame = requestAnimationFrame(scrollOn);
}

function drop() {
  const d = drag;
  drag = null;
  droppedAt = performance.now();
  cancelAnimationFrame(d.frame);
  const o = offset(d.el);
  d.el.style.translate = "";
  home.drop(d.spots[d.at].order.map(t => t.id), d.t.id);      // the home drawn in that order
  for (const el of tiles()) el.style.order = "";
  d.el.classList.replace("lifted", "landing");       // still over the others till it is in its place
  const done = () => d.el.classList.remove("landing");
  const a = slide(d.el, o.x, o.y);
  if (a) a.finished.then(done, done); else done();
  home.released();
}

// Out of it, a tile still up put down where it is
export function doneEditing() {
  if (drag) drop();
  set(false);
}

function unpress() {
  if (!press) return;
  clearTimeout(press.timer);
  press = null;
  setTimeout(() => { if (!holding()) home.released(); }, 60);       // past the tap's click, which wants its target there
}

// el: the home. what: { can(): whether they may be put in order now, list(): the tiles on it in order, place(list): their widths for an order, drop(ids, id): the order to
// keep with the tile id just put down, released(): what was not drawn meanwhile may be }
export function arrange(el, what) {
  box = el;
  home = what;
  box.addEventListener("pointerdown", e => {
    const tile = e.target.closest(".tile");
    if (!tile || !e.isPrimary || e.button !== 0 || holding() || !home.can()) return;
    press = { id: e.pointerId, x: e.clientX, y: e.clientY, el: tile, timer: setTimeout(lift, on ? LIFT_MS : HOLD_MS) };
  });
  addEventListener("pointermove", e => {
    if (press?.id === e.pointerId && Math.hypot(e.clientX - press.x, e.clientY - press.y) > SLOP_PX) unpress();
    if (drag?.id !== e.pointerId) return;
    drag.x = e.clientX;
    drag.y = e.clientY;
    move();
  });
  for (const n of ["pointerup", "pointercancel"]) addEventListener(n, e => {
    if (press?.id === e.pointerId) unpress();
    if (drag?.id === e.pointerId) drop();
  });
  // The home's own scroll under a tile that is up; not passive, so that it can be stopped
  box.addEventListener("touchmove", e => { if (drag && e.cancelable) e.preventDefault(); }, { passive: false });
  // The browser's own long press (Android's menu, a cover's drag with a mouse)
  box.addEventListener("contextmenu", e => { if (on || press) e.preventDefault(); });
  box.addEventListener("dragstart", e => e.preventDefault());

  // Before anything else hears it: while they wiggle a tap opens nothing, and one beside them ends it
  document.addEventListener("click", e => {
    if (!on) return;
    const bar = e.target.closest(".top"), tile = e.target.closest("section.home .tile");
    if (bar || e.target.closest("section.home")) { e.stopPropagation(); e.preventDefault(); }
    if (bar || !tile && performance.now() - droppedAt > GHOST_MS) doneEditing();
  }, true);
  document.addEventListener("keydown", e => {
    if (!on) return;
    if (e.key === "Escape") { e.stopPropagation(); doneEditing(); }
    else if (e.target.closest("section.home") && (e.key === "Enter" || e.key === " ")) { e.stopPropagation(); e.preventDefault(); }
  }, true);
}
