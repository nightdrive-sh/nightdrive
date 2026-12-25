// A tile of the home resized by the handle on its corner while they wiggle (homeedit.js, #5960): it snaps through the
// sizes it has something to show at (homepack.js SIZES), its inside with it, and the others flow around it as it goes.
// The tile stays in its row, on the edge across from the handle, which is on the lower corner it has room to grow
// towards. Between two sizes it gives a little towards the finger: with its margins, as they grow a grid's stretched
// tile without moving the others. Let go, the order is as the home then reads from its top left.
import { SIZES, reading } from "./homepack.js";
import { allowed, cells, holdTall } from "./homelayout.js";
import { edgeScroll, place, slideAll } from "./homeslide.js";
import { moves } from "./viewslide.js";

const SLOP_PX = 4;           // a tap on the handle changes nothing
const STICK_PX = 10;         // the size it has holds on this much, so it doesn't flicker halfway between two
const GIVE = .22, GIVE_PX = 26;      // how far the tile follows the finger between two sizes
const ROOM_PX = 24;          // shown past the tile's edge when the home scrolls to it
const DOWN_PX = 40;          // this near the bottom edge is held down at it
const STEP_MS = 600;
const LAND_MS = 300;         // hometiles.css's way back from that, and a little

let s = null;                // the resize under way
export const sizing = pointer => !!s && (pointer === undefined || s.id === pointer);     // this finger's, or any

// Each low tile's handle to the side it has more room on
export function sides(box) {
  const w = box.clientWidth, left = box.offsetLeft;
  for (const el of box.querySelectorAll(".tile.low")) {
    const p = place(el);
    el.classList.toggle("from-right", w - (p.x - left) - p.w < p.x - left - 1);
  }
}

// The finger where the tiles' places are measured (offsetLeft and Top), however the home is scrolled
function finger() {
  const r = s.el.offsetParent.getBoundingClientRect();
  return { x: s.x - r.left, y: s.y - r.top + s.box.scrollTop };
}

export function grab(e, el, box, home) {
  s = { id: e.pointerId, box, home, el, x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, at: -1, moved: false };
  try { el.setPointerCapture(e.pointerId); } catch { /* already up: its pointerup is on its way */ }
}

function begin() {
  const { box, home, el } = s, list = home.list(), t = list.find(o => o.id === el.dataset.tile), p = place(el);
  const lows = [...box.querySelectorAll(".tile.low")].map(place), g = cells(box);
  const ox = Math.min(...lows.map(o => o.x)), oy = Math.min(...lows.map(o => o.y)), px = g.cell + g.gap, py = g.row + g.gap;
  // Its cells: those it is over, when the home wasn't in cells yet
  const x = Math.round((p.x - ox) / px), right = Math.min(g.cols, Math.round((p.x + p.w + g.gap - ox) / px));
  const y = Math.round((p.y - oy) / py), left = el.classList.contains("from-right"), f = finger();
  // Every size it can have here and where its handle's corner would be
  s.sizes = allowed(t).map(({ name, w, h }) => {
    const at = left ? Math.max(0, right - w) : Math.min(x, g.cols - w);
    return { name, x: at, cx: ox + (left ? at * px : (at + w) * px - g.gap), cy: oy + (y + h) * py - g.gap };
  });
  // The size it has, or is nearest to in a home without them: let go at that, nothing was changed
  const off = z => Math.hypot(z.cx - (left ? p.x : p.x + p.w), z.cy - p.y - p.h);
  s.first = el.dataset.at ? +el.dataset.at : s.sizes.reduce((b, z, i) => off(z) < off(s.sizes[b]) ? i : b, 0);
  Object.assign(s, { moved: true, t, list, left, row: y, oy, py, dx: f.x - (left ? p.x : p.x + p.w), dy: f.y - p.y - p.h });
  s.letTall = holdTall(box);
  // Room under the last row, so a home that gets shorter meanwhile isn't scrolled up from under the finger
  box.style.paddingBottom = `${parseFloat(getComputedStyle(box).paddingBottom) + SIZES.at(-1).h * py}px`;
  el.classList.add("sizing");
  s.frame = requestAnimationFrame(scrollOn);
}

// The tile from where it was seen (was) to its place, gx and gy larger than it: at once there, then its margins' own
// transition (hometiles.css) takes it
function settle(el, was, gx = 0, gy = 0, left = false) {
  if (was && moves()) {
    el.style.transition = "none";
    el.style.margin = "0px";
    const p = place(el);
    el.style.margin = `${was.y - p.y}px ${p.x + p.w - was.x - was.w}px ${p.y + p.h - was.y - was.h}px ${was.x - p.x}px`;
    el.getBoundingClientRect();
    el.style.transition = "";
  }
  el.style.margin = left ? `0px 0px ${-gy}px ${-gx}px` : `0px ${-gx}px ${-gy}px 0px`;
}

export function resize(e) {
  if (e) { s.x = e.clientX; s.y = e.clientY; }
  if (!s.moved) {
    if (Math.hypot(s.x - s.x0, s.y - s.y0) < SLOP_PX) return;
    begin();
  }
  const f = finger(), x = f.x - s.dx, y = f.y - s.dy;
  // Sideways counts half: pulled straight down, a tile that must be wide to be tall widens by itself
  const far = (z, i) => Math.hypot((z.cx - x) / 2, z.cy - y) - (i === s.at ? STICK_PX : 0);
  let best = 0;
  s.sizes.forEach((z, i) => { if (far(z, i) < far(s.sizes[best], best)) best = i; });
  const z = s.sizes[best], give = d => Math.max(-GIVE_PX, Math.min(GIVE_PX, d * GIVE));
  let was = null;
  if (best !== s.at) {
    was = place(s.el);
    if (s.at >= 0) navigator.vibrate?.(8);
    s.at = best;
    s.since = performance.now();
    slideAll(s.box, () => { s.places = s.home.size(s.t, z.name, { id: s.t.id, x: z.x, y: s.row }); }, s.el);
  }
  settle(s.el, was, give(s.left ? z.cx - x : x - z.cx), give(y - z.cy), s.left);
}

// Near the home's edge it scrolls the tile's own top or bottom into view, no further, and that alone changes no size.
// Under a tile in the last row there may be no room to pull to: held down at the bottom edge it takes the next size after
// a moment, and the one after that. (Only once it has moved: a handle low on the screen is taken hold of there)
function scrollOn() {
  if (!s) return;
  const { box } = s, z = s.sizes[s.at], next = s.sizes[s.at + 1], was = box.scrollTop, now = performance.now();
  if (z && edgeScroll(box, s.y, s.oy + s.row * s.py - ROOM_PX - box.offsetTop, z.cy + ROOM_PX - box.offsetTop - box.clientHeight)) {
    s.dy += box.scrollTop - was;
  }
  const down = s.y > box.getBoundingClientRect().bottom - DOWN_PX && s.y - s.y0 > 2 * SLOP_PX;
  if (!down || !next) s.since = now;
  else if (now - s.since > STEP_MS) {
    s.since = now;
    s.dy = finger().y - next.cy;
    s.dx = finger().x - next.cx;
    resize();
  }
  if (s) s.frame = requestAnimationFrame(scrollOn);
}

export function dropSize(cancelled) {
  const d = s;
  s = null;
  if (!d.moved) return;
  cancelAnimationFrame(d.frame);
  const { box, el } = d, seen = () => { const p = place(el); return { ...p, y: p.y - box.scrollTop }; }, was = seen();
  el.classList.replace("sizing", "landing");
  slideAll(box, () => {
    d.letTall();
    box.style.paddingBottom = "";
    if (cancelled || d.at === d.first) return d.home.drop(d.list.map(t => t.id), d.t.id);
    const talls = d.list.filter(t => t.size === "tall").map(t => t.id);
    d.home.drop([...talls, ...reading(d.places)], d.t.id, d.sizes[d.at].name);
  }, el);
  settle(el, { ...was, y: was.y + box.scrollTop });
  setTimeout(() => {
    if (s?.el === el) return;           // taken hold of again
    el.classList.remove("landing");
    el.style.margin = "";
  }, LAND_MS);
}
