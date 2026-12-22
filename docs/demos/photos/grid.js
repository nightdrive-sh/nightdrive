// The timeline's grid, drawn on one canvas over a plain scroller: only what is in sight is drawn, whatever the library's
// size, and a zoom or a deletion can move every tile at once. Two motions:
//   zoom   the old size grows or shrinks around the photo under the pointer while the new one comes in over it
//   flow   the tiles slide to their new places (something deleted, moved or put back; rows ↔ squares)
"use strict";
const Grid = (() => {
  const canvas = document.getElementById("grid"), scroller = document.getElementById("scroll"), sizer = document.getElementById("sizer");
  const g = canvas.getContext("2d");
  const G = { photos: [], step: 4, squares: false, levels: false, trash: false, compact: false, pad: 0, rail: 0, cur: null, marks: new Set(), keys: false,
              hover: null, lay: null, hidden: null, onScroll() {}, onPick() {} };
  let W = 0, H = 0, anim = null, live = 1, liveAt = [0, 0], dirty = true, fading = false;
  const ladder = () => G.levels ? Layout.LEVELS : Layout.SMOOTH;
  const ease = t => 1 - Math.pow(1 - t, 3), lerp = (a, b, t) => a + (b - a) * t;
  const inner = () => Math.max(120, W - G.pad * 2 - G.rail);
  const make = () => Layout.make(G.photos, inner(), ladder()[G.step], G);
  const max = () => Math.max(0, (G.lay ? G.lay.height : 0) - H);
  function scrollTo(y) { sizer.style.height = G.lay.height + "px"; scroller.scrollTop = Math.max(0, Math.min(max(), y)); dirty = true; }

  function resize() {
    const r = scroller.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    if (r.width === W && r.height === H && canvas.width === Math.round(W * d)) return;
    const keep = topPhoto();
    W = r.width; H = r.height; canvas.width = Math.round(W * d); canvas.height = Math.round(H * d);
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    relayout(keep);
  }
  function topPhoto() {                      // the photo at the top of the page, which a new layout keeps there
    if (!G.lay) return null;
    const y = scroller.scrollTop; if (y < 4) return null;
    for (const b of G.lay.bands) if (b.y + b.h > y) for (const t of b.tiles) if (t.y + t.h > y) return { id: t.p.id, dy: t.y - y };
    return null;
  }
  function relayout(keep) {
    G.lay = make(); anim = null;
    const t = keep && G.lay.byId.get(keep.id);
    scrollTo(t ? t.y - keep.dy : scroller.scrollTop);
  }
  // Another view, its first photo at the top
  function show(photos, o) { Object.assign(G, o); G.photos = photos; G.marks.clear(); G.cur = photos[0] ? photos[0].id : null; G.lay = make(); anim = null; scrollTo(0); G.onScroll(); }
  // The same view with other photos in it, or laid out another way: every tile slides from where it was
  function flowTo(change) {
    const old = G.lay, from = scroller.scrollTop, keep = topPhoto();
    change(); G.lay = make();
    const t = keep && G.lay.byId.get(keep.id);
    scrollTo(t ? t.y - keep.dy : from);
    anim = { kind: "flow", old, from, t0: performance.now(), ms: 320 };
    G.onScroll();
  }
  // One step denser (-1) or larger (+1), or to step `to`, around the point at (canvas px; default: the picked photo if
  // in sight, else the middle)
  function zoom(d, at, to, ontoId) {
    const step = Math.max(0, Math.min(ladder().length - 1, to === undefined ? G.step + d : to));
    if (step === G.step || !G.lay || !G.photos.length) { live = 1; dirty = true; return; }
    const y0 = scroller.scrollTop, pick = !at && G.cur && G.lay.byId.get(G.cur);
    if (!at) at = pick && pick.y + pick.h > y0 && pick.y < y0 + H ? [G.pad + pick.x + pick.w / 2, pick.y - y0 + pick.h / 2] : [W / 2, H / 2];
    const a = near(at[0], at[1]), old = G.lay;
    const id = ontoId || a.p.id;
    G.step = step; G.lay = make();
    const b = G.lay.byId.get(id), fx = clamp((at[0] - G.pad - a.x) / a.w), fy = clamp((at[1] + y0 - a.y) / a.h);
    // Into a month from its year's card: at the page's top, heading and all; into the days: the photo in the middle
    if (ontoId) scrollTo(G.lay.page ? G.lay.bands.find(q => q.tiles.includes(b)).y : b.y + b.h / 2 - H / 2); else scrollTo(y0 < 8 ? 0 : b.y + b.h * fy - at[1]);     // at the top it stays at the top
    const s = Math.max(.35, Math.min(3, b.h / a.h)), y1 = scroller.scrollTop;
    anim = { kind: "zoom", old, from: y0, t0: performance.now(), ms: old.page || G.lay.page ? 380 : 280, s, s0: live,
             p0: [G.pad + a.x + a.w * fx, a.y + a.h * fy - y0], p1: [G.pad + b.x + b.w * fx, b.y + b.h * fy - y1] };
    live = 1; if (G.lay.page !== "years") G.cur = id;
    G.onScroll(); G.onPick();
  }
  const clamp = v => Math.max(0, Math.min(1, v));
  // The tile at a point of the canvas, or the nearest
  function at(x, y) {
    x -= G.pad; y += scroller.scrollTop;
    for (const b of bandsIn(G.lay, y, y)) for (const t of b.tiles) if (x >= t.x && x < t.x + t.w && y >= t.y && y < t.y + t.h) return t;
    return null;
  }
  function near(x, y) {
    const hit = at(x, y); if (hit) return hit;
    x -= G.pad; y += scroller.scrollTop;
    let best = null, d = Infinity;
    for (const b of bandsIn(G.lay, y - H, y + H)) for (const t of b.tiles) {
      const e = Math.hypot(Math.max(t.x - x, 0, x - t.x - t.w), Math.max(t.y - y, 0, y - t.y - t.h)); if (e < d) d = e, best = t;
    }
    return best || G.lay.order[0];
  }
  function bandsIn(lay, y0, y1) {
    const b = lay.bands; let lo = 0, hi = b.length;
    while (lo < hi) { const m = lo + hi >> 1; if (b[m].y + b[m].h < y0) lo = m + 1; else hi = m; }
    const out = []; for (; lo < b.length && b[lo].y <= y1; lo++) out.push(b[lo]); return out;
  }

  // ← → by order; ↑ ↓ to the nearest tile of the row above or below
  function move(dx, dy) {
    const o = G.lay.order; if (!o.length) return null;
    let i = o.indexOf(G.lay.byId.get(G.cur)); if (i < 0) i = 0;
    if (dx) i = Math.max(0, Math.min(o.length - 1, i + dx));
    else {
      const t = o[i], cx = t.x + t.w / 2; let j = i, row = null, best = null, d = Infinity;
      while (o[j + dy]) {
        j += dy; const q = o[j];
        if (dy > 0 ? q.y < t.y + t.h - 1 : q.y + q.h > t.y + 1) continue;
        if (row === null) row = q.y; else if (Math.abs(q.y - row) > 1) break;
        const e = Math.abs(q.x + q.w / 2 - cx); if (e < d) d = e, best = j;
      }
      if (best !== null) i = best;
    }
    return pick(o[i].p.id);
  }
  function pick(id, still) {
    G.cur = id; dirty = true;
    const t = G.lay.byId.get(id);
    if (t && !still) {
      const y = scroller.scrollTop, over = G.lay.page ? 44 : 34;
      if (t.y - over < y) scrollTo(t.y - over); else if (t.y + t.h + 12 > y + H) scrollTo(t.y + t.h + 12 - H);
    }
    G.onPick();
    return id;
  }
  // Where a photo's tile is in the window (for the viewer, which grows out of it), null when out of sight
  function rectOf(id) {
    const t = G.lay && G.lay.byId.get(id), r = scroller.getBoundingClientRect(); if (!t) return null;
    const y = t.y - scroller.scrollTop; if (y + t.h < 0 || y > H) return null;
    return { x: r.left + G.pad + t.x, y: r.top + y, w: t.w, h: t.h };
  }

  // --- Drawing ---
  const C = { title: "#ffffff", text: "#c9bdd3", faint: "#6a6074", primary: "#c071eb", solid: "#171822" };
  function crop(img, w, h, x, y, W2, H2) {       // the picture filling the tile, what doesn't fit cut from its sides
    const k = Math.max(W2 / w, H2 / h), sw = W2 / k, sh = H2 / k;
    g.drawImage(img, (w - sw) / 2, (h - sh) / 2, sw, sh, x, y, W2, H2);
  }
  function tile(t, x, y, w, h, alpha, now, plain) {
    let p = t.p;
    if (p.id === G.hidden) return;
    if (t.covers && G.hover === t && !plain) p = t.covers[Math.min(t.covers.length - 1, Math.floor(clamp((G.hoverX - G.pad - t.x) / t.w) * t.covers.length))];
    const marked = G.marks.has(p.id), cur = p.id === G.cur && !G.lay.page, radius = t.round || (h > 90 ? 5 : h > 40 ? 3 : 0);
    if (marked) {
      g.globalAlpha = alpha; g.fillStyle = "rgba(192,113,235,.32)"; g.beginPath(); g.roundRect(x, y, w, h, radius); g.fill();
      const m = Math.min(12, h * .07); x += m; y += m; w -= m * 2; h -= m * 2;
    }
    const th = Thumbs.get(p, Math.max(w, h)), k = th ? Math.min(1, (now - th.born) / 200) : 0;
    g.save();
    if (radius) { g.beginPath(); g.roundRect(x, y, w, h, radius); g.clip(); }
    if (k < 1) { fading = fading || !!th; g.globalAlpha = alpha; g.fillStyle = Scenes.tone(p); g.fillRect(x, y, w, h); }
    if (th) { g.globalAlpha = alpha * k; crop(th.c, th.c.width, th.c.height, x, y, w, h); }
    g.globalAlpha = alpha;
    if (G.trash) { g.fillStyle = "rgba(23,24,34,.28)"; g.fillRect(x, y, w, h); }
    if (G.hover === t && !plain) { g.fillStyle = "rgba(255,255,255,.07)"; g.fillRect(x, y, w, h); }
    if (t.more) { g.fillStyle = "rgba(11,11,16,.62)"; g.fillRect(x, y, w, h); g.fillStyle = "#fff"; g.font = "600 17px Inter Variable, Inter, sans-serif"; g.textAlign = "center"; g.fillText("+" + t.more, x + w / 2, y + h / 2 + 6); g.textAlign = "left"; }
    if (t.title) {
      const f = g.createLinearGradient(0, y + h * .45, 0, y + h); f.addColorStop(0, "rgba(0,0,0,0)"); f.addColorStop(1, "rgba(0,0,0,.6)"); g.fillStyle = f; g.fillRect(x, y, w, h);
      g.fillStyle = "#fff"; g.font = "600 30px Inter Variable, Inter, sans-serif"; g.fillText(t.title, x + 18, y + h - 36);
      g.font = "500 13px Inter Variable, Inter, sans-serif"; g.fillStyle = "rgba(255,255,255,.75)"; g.fillText(p !== t.p ? Layout.monthName(p.t) : t.sub, x + 18, y + h - 16);
    }
    g.restore();
    if (cur && !plain) {                     // the picked one: a frame just outside it, the window's ground between
      const o = h > 60 ? 3 : 1; g.globalAlpha = alpha; g.lineWidth = 2; g.strokeStyle = G.keys ? C.primary : "rgba(192,113,235,.75)";
      g.beginPath(); g.roundRect(x - o, y - o, w + o * 2, h + o * 2, radius + o); g.stroke();
    }
    if (marked) {
      const r = h > 60 ? 10 : 6; g.globalAlpha = alpha; g.fillStyle = C.primary; g.beginPath(); g.arc(x + r + 5, y + r + 5, r, 0, 7); g.fill();
      g.strokeStyle = C.solid; g.lineWidth = r / 5; g.beginPath(); g.moveTo(x + 5 + r * .55, y + 5 + r * 1.02); g.lineTo(x + 5 + r * .88, y + 5 + r * 1.36); g.lineTo(x + 5 + r * 1.46, y + 5 + r * .68); g.stroke();
    }
  }
  function heads(b, dy, alpha) {
    for (const t of b.heads) {
      g.globalAlpha = alpha; g.fillStyle = t.big ? C.title : C.text;
      g.font = t.big ? `600 ${G.compact ? 17 : 20}px Inter Variable, Inter, sans-serif` : "500 13px Inter Variable, Inter, sans-serif";
      const x = G.pad + t.x; g.fillText(t.text, x, t.y + dy);
      const w = g.measureText(t.text).width;
      g.font = "400 12px Inter Variable, Inter, sans-serif"; g.fillStyle = C.faint; if (t.sub) g.fillText(t.sub, x + w + (t.big ? 10 : 7), t.y + dy);
    }
  }
  function page(lay, scroll, alpha, now, plain, move) {
    const [s, px, py, ox, oy] = move || [1, 0, 0, 0, 0];        // scaled by s so that the point (ox, oy) lands on (px, py)
    g.save(); g.translate(px, py); g.scale(s, s); g.translate(-ox, -oy);
    const y0 = scroll + oy - py / s - 30, y1 = scroll + oy + (H - py) / s + 30;
    for (const b of bandsIn(lay, y0, y1)) {
      heads(b, -scroll, alpha);
      for (const t of b.tiles) if (t.y + t.h > y0 && t.y < y1) tile(t, G.pad + t.x, t.y - scroll, t.w, t.h, alpha, now, plain);
    }
    g.restore();
  }
  function flowing(e, now) {
    const y = scroller.scrollTop, a = anim, seen = new Set();
    for (const b of bandsIn(G.lay, y - 60, y + H + 60)) {
      heads(b, -y, e);
      for (const t of b.tiles) {
        const o = a.old.byId.get(t.p.id); seen.add(t.p.id);
        const far = !o || Math.abs(o.y - a.from - t.y + y) > H * 1.2;
        const x1 = G.pad + t.x, y1 = t.y - y;
        if (far) { const k = .85 + .15 * e; tile(t, x1 + t.w * (1 - k) / 2, y1 + t.h * (1 - k) / 2, t.w * k, t.h * k, e, now); }
        else tile(t, lerp(G.pad + o.x, x1, e), lerp(o.y - a.from, y1, e), lerp(o.w, t.w, e), lerp(o.h, t.h, e), 1, now);
      }
    }
    for (const b of bandsIn(a.old, a.from, a.from + H)) for (const o of b.tiles) if (!seen.has(o.p.id) && !G.lay.byId.has(o.p.id)) {
      const k = 1 - .3 * e; tile(o, G.pad + o.x + o.w * (1 - k) / 2, o.y - a.from + o.h * (1 - k) / 2, o.w * k, o.h * k, 1 - e, now, true);
    }
  }
  function frame(now) {
    requestAnimationFrame(frame);
    if (!G.lay || !(dirty || anim || fading)) return;
    dirty = fading = false;
    const d = window.devicePixelRatio || 1; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
    const y = scroller.scrollTop;
    if (anim) {
      const e = ease(clamp((now - anim.t0) / anim.ms)), a = anim;
      if (a.kind === "flow") flowing(e, now);
      else {
        const px = lerp(a.p0[0], a.p1[0], e), py = lerp(a.p0[1], a.p1[1], e);
        page(a.old, a.from, 1 - e * e, now, true, [lerp(a.s0, a.s, e), px, py, ...a.p0]);
        page(G.lay, y, e, now, true, [lerp(a.s0 / a.s, 1, e), px, py, ...a.p1]);
      }
      if (e >= 1) { anim = null; dirty = true; }
    } else page(G.lay, y, 1, now, false, live !== 1 ? [live, ...liveAt, ...liveAt] : null);
    if (Thumbs.work()) dirty = true;
  }
  requestAnimationFrame(frame);

  // --- Pinch (a touchpad's comes as Ctrl + wheel): the page follows the fingers, and takes the next step when it is
  // nearer to it; let go in between, it settles back ---
  let settle = 0;
  scroller.addEventListener("wheel", e => {
    if (!(e.ctrlKey || e.metaKey)) return;
    e.preventDefault(); if (!G.lay || anim) return;
    const r = scroller.getBoundingClientRect(); liveAt = [e.clientX - r.left, e.clientY - r.top];
    const L = ladder(), up = e.deltaY < 0, edge = up ? G.step === L.length - 1 : G.step === 0;
    live *= Math.exp(-Math.max(-40, Math.min(40, e.deltaY)) * (edge ? .002 : .009)); live = Math.max(edge ? .94 : .5, Math.min(edge ? 1.06 : 2, live));
    if (!edge && live > 1.24) zoom(1, liveAt); else if (!edge && live < .8) zoom(-1, liveAt);
    dirty = true; clearTimeout(settle);
    settle = setTimeout(function back() { live += (1 - live) * .35; if (Math.abs(live - 1) < .004) live = 1; else settle = setTimeout(back, 16); dirty = true; }, 140);
  }, { passive: false });
  scroller.addEventListener("scroll", () => { dirty = true; G.onScroll(); });
  new ResizeObserver(resize).observe(scroller);

  return Object.assign(G, { canvas, scroller, resize, relayout: () => relayout(topPhoto()), show, flowTo, zoom, at, move, pick, rectOf, scrollTo, max, ladder,
                            draw: () => { dirty = true; }, size: () => [W, H], tileOf: id => G.lay.byId.get(id) });
})();
