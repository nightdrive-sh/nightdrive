// One device's home: its tiles, held to arrange them (homeedit.js' times and wiggle, #5945), dragged to another place, and
// resized by the handle on a corner. The tiles stand by their own left and top, so a change of place or size is a CSS
// transition from wherever each one is.
"use strict";
const HOLD_MS = 500, LIFT_MS = 160, SLOP_PX = 10, EDGE_PX = 72, EDGE_SPEED = 12;       // homeedit.js
const GAP = 12, CELL = 80;       // a column is at least about this wide; their number goes by fours, a wide tile's width
const GIVE = .22;                // how far the tile follows the finger between two sizes
const STICK_PX = 10;             // the size it has holds on this much, so it doesn't flicker halfway between two

class Home {
  constructor(root, start) {
    this.root = root; this.start = start;
    root.innerHTML = `<header><div class="brand"><i></i><span>nightdrive</span></div><div class="right">`
      + `<button class="panel" aria-label="Dictate and Actions">${Desk.icon("panel-right")}</button><button class="done">Done</button></div></header>`
      + `<div class="board"><div class="scroll"><div class="grid"></div></div><aside><span>Dictate</span>${Desk.icon("mic")}</aside></div>`;
    this.box = root.querySelector(".scroll"); this.grid = root.querySelector(".grid");
    this.reset(); this.listen();
    new ResizeObserver(() => { if (!this.hand) this.lay(); }).observe(this.box);
  }

  reset() {
    this.edit(false);
    this.list = this.start.map(([id, at]) => ({ id, at, w: SIZES[at][0], h: SIZES[at][1] }));
    this.grid.innerHTML = "";
    for (const t of this.list) {
      const el = document.createElement("div");
      el.className = "tile"; el.dataset.id = t.id;
      el.innerHTML = `<div class="faces"></div><div class="handle" aria-hidden="true"><i></i></div>`;
      this.grid.append(el);
    }
    this.lay();
  }

  el(id) { return this.grid.querySelector(`[data-id="${id}"]`); }
  edit(on) { this.editing = on; this.root.classList.toggle("arranging", on); }
  // Device pixels to the page's: a device on the desk is drawn smaller whole
  get scale() { return this.box.getBoundingClientRect().width / this.box.offsetWidth || 1; }
  // The finger in the grid's own measure
  spot(e) { const r = this.grid.getBoundingClientRect(), s = this.scale; return { x: (e.clientX - r.left) / s, y: (e.clientY - r.top) / s }; }

  measure() {
    const w = this.grid.clientWidth;
    this.cols = Math.max(4, 4 * Math.round((w + GAP) / (CELL + GAP) / 4));
    this.cell = (w - GAP * (this.cols - 1)) / this.cols;
  }
  px(p) { const c = this.cell + GAP; return { x: p.x * c, y: p.y * c, w: p.w * c - GAP, h: p.h * c - GAP }; }

  lay(pinned) {
    if (!this.box.offsetWidth) return;
    this.measure();
    const { at, rows } = pack(this.list, this.cols, pinned);
    this.at = at;
    this.grid.style.height = `${this.px({ x: 0, y: 0, w: 1, h: rows }).h}px`;
    for (const t of this.list) this.show(t);
  }

  show(t) {
    const el = this.el(t.id), p = at => this.px(at), at = this.at[t.id], b = p(at);
    if (this.hand?.id !== t.id || this.hand.kind !== "drag") el.style.translate = `${b.x}px ${b.y}px`;
    el.style.width = `${b.w}px`; el.style.height = `${b.h}px`;
    // The corner with more room to grow to; it keeps its side while it is held
    if (this.hand?.id !== t.id) el.classList.toggle("from-right", this.cols - at.x - at.w < at.x);
    el.style.setProperty("--turn", `${[.9, .7, .35, .3, .25][t.at]}deg`);
    this.paint(t);
  }

  // The tile's inside. Another size's fades in over the old one, each laid out at its own full size, so no line wraps anew
  // while the tile grows
  paint(t, again) {
    const faces = this.el(t.id).querySelector(".faces"), b = this.px(this.at[t.id]);
    let f = faces.querySelector(".face:not(.old)");
    if (!f || f.dataset.at !== String(t.at)) {
      f?.classList.add("old");
      if (f) setTimeout(f => f.remove(), 200, f);
      f = document.createElement("div");
      f.className = `face s${t.at}`; f.dataset.at = t.at;
      f.innerHTML = face(t.id, t.at);
      faces.append(f);
    } else if (again) f.innerHTML = face(t.id, t.at);
    f.style.width = `${b.w - 2}px`; f.style.height = `${b.h - 2}px`;
  }

  // ---- a finger ----
  listen() {
    this.box.addEventListener("pointerdown", e => {
      const el = e.target.closest(".tile");
      if (!el || !e.isPrimary || e.button !== 0 || this.hand || this.press) return;
      const id = el.dataset.id;
      if (this.editing && e.target.closest(".handle")) { e.preventDefault(); return this.grab(e, id); }
      this.press = { e, id, timer: setTimeout(() => this.lift(), this.editing ? LIFT_MS : HOLD_MS) };
    });
    addEventListener("pointermove", e => {
      const p = this.press;
      if (p?.e.pointerId === e.pointerId && Math.hypot(e.clientX - p.e.clientX, e.clientY - p.e.clientY) > SLOP_PX) this.unpress();
      if (this.hand?.pointer !== e.pointerId) return;
      this.hand.e = e;
      this.move();
    });
    for (const n of ["pointerup", "pointercancel"]) addEventListener(n, e => {
      if (this.press?.e.pointerId === e.pointerId) this.unpress();
      if (this.hand?.pointer === e.pointerId) this.drop();
    });
    this.box.addEventListener("touchmove", e => { if (this.hand && e.cancelable) e.preventDefault(); }, { passive: false });
    this.root.addEventListener("contextmenu", e => e.preventDefault());
    this.root.addEventListener("click", e => this.click(e));
    addEventListener("keydown", e => { if (e.key === "Escape") { if (this.hand) this.drop(); this.edit(false); } });
  }
  unpress() { clearTimeout(this.press.timer); this.press = null; }

  click(e) {
    if (e.target.closest(".panel")) return this.root.classList.toggle("no-panel");
    if (e.target.closest(".done")) return this.edit(false);
    const tile = e.target.closest(".tile"), act = e.target.closest("[data-act]");
    if (this.editing) { if (!tile && performance.now() - (this.dropped || 0) > 350) this.edit(false); return; }
    if (act) control(tile.dataset.id, act.dataset.act);
  }

  hold(e, id, kind, more) {
    this.hand = { e, id, kind, pointer: e.pointerId, t: this.list.find(t => t.id === id), ...more };
    this.edit(true);
    try { this.box.setPointerCapture(e.pointerId); } catch { /* already up: its pointerup is on its way */ }
    this.root.classList.add("busy");
    this.hand.frame = requestAnimationFrame(() => this.edge());
  }

  // ---- another place ----
  lift() {
    const { e, id } = this.press, i = this.list.findIndex(t => t.id === id), t = this.list[i], b = this.px(this.at[id]), s = this.spot(e);
    this.press = null;
    // Each place in the order, and where the tile would then be
    const rest = this.list.filter(o => o !== t);
    const spots = this.list.map((_, n) => {
      const order = [...rest.slice(0, n), t, ...rest.slice(n)];
      return { order, ...this.px(pack(order, this.cols).at[id]) };
    });
    this.hold(e, id, "drag", { spots, n: i, dx: s.x - b.x, dy: s.y - b.y });
    this.el(id).classList.add("lifted");
    navigator.vibrate?.(10);
    this.move();
  }

  drag() {
    const h = this.hand, s = this.spot(h.e), b = h.spots[h.n];
    // homeedit.js' nearest(): the place it has stays while the finger is over it
    const far = p => Math.hypot(Math.max(p.x - s.x, 0, s.x - p.x - p.w), Math.max(p.y - s.y, 0, s.y - p.y - p.h));
    const mid = p => Math.hypot(p.x + p.w / 2 - s.x, p.y + p.h / 2 - s.y);
    let best = h.n;
    h.spots.forEach((p, n) => {
      const by = far(p) - far(h.spots[best]);
      if (by < -.5 || (best !== h.n && by < .5 && mid(p) < mid(h.spots[best]) - .5)) best = n;
    });
    if (h.spots[best].x !== b.x || h.spots[best].y !== b.y) { h.n = best; this.list = h.spots[best].order; this.lay(); }
    this.el(h.id).style.translate = `${s.x - h.dx}px ${s.y - h.dy}px`;
  }

  // ---- another size ----
  grab(e, id) {
    const el = this.el(id), a = this.at[id], left = el.classList.contains("from-right"), b = this.px(a), s = this.spot(e);
    // Every size the tile can have here, where it would be and its handle's corner: it stays in its row and on the edge
    // across from the handle, moved in only as far as the home's own edge makes it
    const sizes = SIZES.map(([w, h]) => {
      const x = left ? Math.max(0, a.x + a.w - w) : Math.min(a.x, this.cols - w), p = this.px({ x, y: a.y, w, h });
      return { x, w, h, cx: left ? p.x : p.x + p.w, cy: p.y + p.h };
    });
    this.hold(e, id, "size", { sizes, left, y: a.y, dx: s.x - (left ? b.x : b.x + b.w), dy: s.y - (b.y + b.h) });
    el.classList.add("sizing");
    this.root.dataset.sizing = "";
    this.move();
  }

  size() {
    const h = this.hand, s = this.spot(h.e), t = h.t, max = APP[h.id].max, x = s.x - h.dx, y = s.y - h.dy;
    // Sideways counts half: pulled straight down, a tile that must be wide to be tall widens by itself
    const far = (z, i) => Math.hypot((z.cx - x) / 2, z.cy - y) - (i === t.at ? STICK_PX : 0);
    let best = 0;
    h.sizes.forEach((z, i) => { if (i <= max && far(z, i) < far(h.sizes[best], best)) best = i; });
    if (best !== t.at) {
      [t.w, t.h] = SIZES[t.at = best];
      navigator.vibrate?.(8);
    }
    if (best !== h.was) { h.was = best; this.lay({ id: h.id, x: h.sizes[best].x, y: h.y }); }
    // Between two sizes the tile gives towards the finger a little
    const z = h.sizes[best], b = this.px(this.at[h.id]), give = d => Math.max(-26, Math.min(26, d * GIVE));
    const gx = give(h.left ? z.cx - x : x - z.cx), gy = give(y - z.cy), el = this.el(h.id);
    el.style.width = `${b.w + gx}px`; el.style.height = `${b.h + gy}px`;
    el.style.translate = `${b.x - (h.left ? gx : 0)}px ${b.y}px`;
    el.dataset.size = `${t.w} × ${t.h}`;
  }

  move() { if (this.hand.kind === "drag") this.drag(); else this.size(); }

  // Held near the home's top or bottom edge, it scrolls under the finger
  edge() {
    const h = this.hand;
    if (!h) return;
    const r = this.box.getBoundingClientRect(), k = this.scale, was = this.box.scrollTop, y = h.e.clientY;
    const up = Math.min(1, (r.top + EDGE_PX * k - y) / (EDGE_PX * k)), down = Math.min(1, (y - r.bottom + EDGE_PX * k) / (EDGE_PX * k));
    // Only once it has moved: a handle low on the screen is taken hold of there
    if (h.moved ||= Math.hypot(h.e.movementX || 0, h.e.movementY || 0) > 0) {
      if (up > 0) this.box.scrollTop -= Math.ceil(up * EDGE_SPEED);
      else if (down > 0) this.box.scrollTop += Math.ceil(down * EDGE_SPEED);
    }
    if (this.box.scrollTop !== was) this.move();
    h.frame = requestAnimationFrame(() => this.edge());
  }

  drop() {
    const h = this.hand, el = this.el(h.id);
    cancelAnimationFrame(h.frame);
    this.hand = null; this.dropped = performance.now();
    // The order now as it reads on the screen, then packed anew: what the next draw gives as well
    if (h.kind === "size") { const order = reading(this.at); this.list.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)); }
    this.root.classList.remove("busy");
    delete this.root.dataset.sizing;
    el.classList.remove("lifted", "sizing");
    el.classList.add("landing");
    setTimeout(() => el.classList.remove("landing"), 300);
    this.lay();
  }
}
