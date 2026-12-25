// How the home's tiles move to their places while they are put in order (homeedit.js) or resized (homesize.js): where
// each is, the slide from where it was, and the home's own scroll under a finger near its edge.
import { moves } from "./viewslide.js";

const EDGE_PX = 72;          // this near the home's top or bottom edge a drag scrolls it
const EDGE_SPEED = 12;       // px a frame at the very edge
const FLIP = { duration: 280, easing: "cubic-bezier(.2, .8, .2, 1)" };

const slides = new WeakMap();      // a tile's move to its new place, under way

export const place = el => ({ x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight });
// How far a slide has a tile from its place now
export function offset(el) {
  const [x, y = 0] = getComputedStyle(el).translate.split(" ").map(parseFloat);
  return { x: x || 0, y };
}

export const still = el => slides.get(el)?.cancel();
export function slide(el, dx, dy) {
  still(el);
  if (!moves() || Math.hypot(dx, dy) < 1) return null;
  const a = el.animate([{ translate: `${dx}px ${dy}px` }, { translate: "0px 0px" }], FLIP);
  slides.set(el, a);
  return a;
}

// change() moves the box's tiles to other places, and all but one slide there from where they are
export function slideAll(box, change, but) {
  const were = new Map([...box.children].filter(el => el !== but).map(el => {
    const p = place(el), o = offset(el);
    return [el, { x: p.x + o.x, y: p.y + o.y }];
  }));
  change();
  for (const [el, w] of were) { const p = place(el); slide(el, w.x - p.x, w.y - p.y); }
}

// Held at y near the box's top or bottom edge, it scrolls, up to `least` and down to `most`. Whether it did
export function edgeScroll(box, y, least, most) {
  const r = box.getBoundingClientRect(), was = box.scrollTop;
  const up = Math.min(1, (r.top + EDGE_PX - y) / EDGE_PX), down = Math.min(1, (y - r.bottom + EDGE_PX) / EDGE_PX);
  if (up > 0) box.scrollTop = Math.min(was, Math.max(least, was - Math.ceil(up * EDGE_SPEED)));
  else if (down > 0) box.scrollTop = Math.max(was, Math.min(most, was + Math.ceil(down * EDGE_SPEED)));
  return box.scrollTop !== was;
}
