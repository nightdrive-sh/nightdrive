// Going far back: the strip at the grid's right edge, in three ways (Scrub.kind). A press or a drag on it goes there.
//   waves   a bar for each month, as long as the month has photos, newest at the top; those near the pointer swell, and
//           a card shows the month and a photo of it before you go
//   years   the years' names where they are on the page, a dot for each month
//   thumb   nothing until the page scrolls: a grip then, and the years beside it while it is dragged
"use strict";
const Scrub = (() => {
  const box = document.getElementById("scrub"), hit = document.getElementById("scrubhit"), g = box.getContext("2d");
  const S = { kind: "waves" };
  const WIDE = 300, ROOM = { waves: 66, years: 58, thumb: 0 };
  let H = 0, over = null, drag = false, show = 0, last = 0, on = false, swell = 0;
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), top = 14, bottom = 18;
  const months = () => Grid.lay ? Grid.lay.months : [];
  // A place on the strip (0–1) ↔ the page's scroll. Waves go by time (each month as high), the others by the page
  function toScroll(f) {
    const m = months(), max = Grid.max(); if (S.kind !== "waves" || m.length < 2) return f * max;
    const i = Math.min(m.length - 1, Math.floor(f * m.length)), a = m[i].y, b = i + 1 < m.length ? m[i + 1].y : Grid.lay.height;
    return Math.min(max, i === 0 && f * m.length < .4 ? 0 : a - 40 + (b - a) * (f * m.length - i));
  }
  function toPlace(y) {
    const m = months(), max = Grid.max(); if (S.kind !== "waves" || m.length < 2) return max ? y / max : 0;
    let i = 0; while (i + 1 < m.length && m[i + 1].y <= y + 41) i++;
    const b = i + 1 < m.length ? m[i + 1].y : Grid.lay.height;
    return (i + clamp((y + 40 - m[i].y) / (b - m[i].y || 1))) / m.length;
  }
  function monthAt(y) { const m = months(); let r = m[0]; for (const q of m) { if (q.y > y + 60) break; if (q.y !== r.y) r = q; } return r; }
  const room = () => on ? (S.kind === "thumb" ? 0 : Grid.compact ? 44 : ROOM[S.kind]) : 0;
  // Only where there is something to go through: a folder of a screenful has no strip
  function fit() { const was = room(); on = !!Grid.lay && Grid.lay.height > Grid.size()[1] * 2.2 && months().length > 6 && !Grid.trash; box.style.display = hit.style.display = on ? "" : "none";
                   hit.style.width = (S.kind === "thumb" ? 26 : room()) + "px"; Grid.rail = room(); if (was !== room()) Grid.relayout(); }

  const font = (w, s) => `${w} ${s}px Inter Variable, Inter, sans-serif`;
  function card(y, m, picture) {
    const w = picture ? 168 : 128, h = picture ? 140 : 46, x = WIDE - (Grid.compact ? 52 : 74) - w, yy = clamp(y - h / 2, 4, H - h - 4);
    g.save(); g.shadowColor = "rgba(0,0,0,.55)"; g.shadowBlur = 22; g.shadowOffsetY = 6; g.fillStyle = "#1f202e"; g.beginPath(); g.roundRect(x, yy, w, h, 10); g.fill(); g.restore();
    if (picture) {
      const t = Thumbs.get(m.p, 160); if (!t) Grid.draw(); const W = w - 12, Hh = 88; g.save(); g.beginPath(); g.roundRect(x + 6, yy + 6, W, Hh, 6); g.clip(); g.fillStyle = Scenes.tone(m.p); g.fillRect(x + 6, yy + 6, W, Hh);
      if (t) { const c = t.c, k = Math.max(W / c.width, Hh / c.height); g.drawImage(c, x + 6 + (W - c.width * k) / 2, yy + 6 + (Hh - c.height * k) / 2, c.width * k, c.height * k); }
      g.restore();
    }
    const ty = yy + (picture ? 114 : 20);
    g.textAlign = "left"; g.fillStyle = "#fff"; g.font = font(600, 14); g.fillText(m.text, x + 12, ty); g.fillStyle = "#9486a3"; g.font = font(400, 12); g.fillText(Layout.count(m.count), x + 12, ty + 17);
  }
  function draw(now) {
    requestAnimationFrame(draw);
    if (!on) return;
    const d = window.devicePixelRatio || 1, h = Grid.size()[1];
    if (h !== H || box.width !== WIDE * d) { H = h; box.width = WIDE * d; box.height = H * d; box.style.width = WIDE + "px"; box.style.height = H + "px"; }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, WIDE, H);
    const m = months(), len = H - top - bottom, y = Grid.scroller.scrollTop, here = top + clamp(toPlace(y)) * len, pointer = drag || over !== null;
    swell += ((pointer ? 1 : 0) - swell) * .25;
    const labels = (at, x, alpha, short) => { let lastY = -99; m.forEach((q, i) => { if (i && m[i - 1].year === q.year) return; const yy = clamp(at(q, i), top + 4, H - bottom); if (yy - lastY < 17) return; lastY = yy;
      g.globalAlpha = alpha; g.textAlign = "right"; g.font = font(500, 11); g.fillStyle = "#9486a3"; g.fillText(short ? "’" + String(q.year).slice(2) : q.year, x, yy + 4); }); g.globalAlpha = 1; };
    if (S.kind === "waves") {
      const most = Math.max(...m.map(q => q.count)), slot = len / m.length, full = Grid.compact ? 18 : 30, cur = monthAt(y + 40);
      m.forEach((q, i) => {
        const yy = top + (i + .5) * slot, nearBy = over === null ? 0 : Math.exp(-Math.pow((yy - over) / 26, 2)) * swell;
        const w = 3 + Math.sqrt(q.count / most) * (full - 3) + nearBy * 22, t = Math.max(1.5, Math.min(slot - 1.2, 4 + nearBy * 3));
        g.fillStyle = q === cur ? "#c071eb" : `rgba(148,134,163,${.38 + nearBy * .5})`; g.beginPath(); g.roundRect(WIDE - 8 - w, yy - t / 2, w, t, t / 2); g.fill();
      });
      labels((q, i) => top + (i + .5) * slot, WIDE - 8 - full - 5 - swell * 0, 1 - swell * .55, Grid.compact);
      if (over !== null) card(over, m[clamp(Math.floor((over - top) / len * m.length), 0, m.length - 1)], true);
    } else if (S.kind === "years") {
      const place = q => top + q.y / Grid.lay.height * len; let lastY = -99; const taken = []; m.forEach((q, i) => { if (!i || m[i - 1].year !== q.year) { const yy = place(q); if (yy - lastY >= 17) { taken.push(yy); lastY = yy; } } });
      let dot = -99; m.forEach(q => { const yy = place(q); if (yy - dot < 5 || taken.some(t => Math.abs(t - yy) < 9)) return; dot = yy; g.fillStyle = "rgba(148,134,163,.4)"; g.beginPath(); g.arc(WIDE - 26, yy, 1.3, 0, 7); g.fill(); });
      labels(place, WIDE - 14, 1, Grid.compact);
      g.fillStyle = "#c071eb"; g.beginPath(); g.roundRect(WIDE - 7, here - 10, 3, 20, 2); g.fill();
      if (over !== null) card(over, monthAt(toScroll(clamp((over - top) / len))), false);
    } else {
      const want = pointer || now - last < 900 ? 1 : 0; show += (want - show) * .14; if (show < .01) return;
      if (drag) { const f = g.createLinearGradient(WIDE - 110, 0, WIDE, 0); f.addColorStop(0, "rgba(23,24,34,0)"); f.addColorStop(.6, "rgba(23,24,34,.85)"); g.globalAlpha = show; g.fillStyle = f; g.fillRect(WIDE - 110, 0, 110, H); }   // the years read over any photo
      if (drag) labels(q => top + q.y / Grid.lay.height * len, WIDE - 34, show, false);
      g.globalAlpha = show; g.fillStyle = drag ? "#c071eb" : "#6a6074"; g.beginPath(); g.roundRect(WIDE - (drag ? 12 : 9), here - 22, drag ? 7 : 5, 44, 4); g.fill();
      if (now - last < 900 || drag) card(here, monthAt(y), false); g.globalAlpha = 1;
    }
  }
  requestAnimationFrame(draw);
  const place = e => e.clientY - hit.getBoundingClientRect().top;
  const go = () => Grid.scrollTo(toScroll(clamp((over - top) / (H - top - bottom))));
  hit.addEventListener("pointerdown", e => { drag = true; hit.setPointerCapture(e.pointerId); over = place(e); go(); });
  hit.addEventListener("pointermove", e => { over = place(e); if (drag) go(); });
  hit.addEventListener("pointerup", () => { drag = false; });
  hit.addEventListener("pointerleave", () => { if (!drag) over = null; });
  hit.addEventListener("wheel", e => Grid.scrollTo(Grid.scroller.scrollTop + e.deltaY), { passive: true });
  return Object.assign(S, { fit, scrolled: () => { last = performance.now(); }, point: y => { over = y; }, monthAt: () => monthAt(Grid.scroller.scrollTop) });
})();
