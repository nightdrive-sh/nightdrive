// Where each photo and heading goes, for a list of photos (newest first), a width and a zoom step. Nothing is drawn
// here (grid.js does): a layout is { bands, byId, months, height }, a band a strip of the page with its tiles and
// headings, so what is in sight is found without going through thousands of tiles.
"use strict";
const Layout = (() => {
  // The zoom's steps, the smallest first. head: what gets a heading. The "levels" way has Years and Months pages of
  // their own under the photos' sizes; the "smooth" way only ever makes the same photos smaller
  const SMOOTH = [{ size: 22, head: "year" }, { size: 44, head: "month" }, { size: 78, head: "month" }, { size: 128, head: "day" },
                  { size: 190, head: "day" }, { size: 280, head: "day" }, { size: 420, head: "day" }];
  const LEVELS = [{ page: "years" }, { page: "months" }, { size: 128, head: "day" }, { size: 190, head: "day" }, { size: 280, head: "day" }];
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const WD = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const monthName = t => { const d = new Date(t); return `${MONTHS[d.getMonth()]} ${d.getFullYear()}`; };
  const dayName = t => { const d = new Date(t); return `${WD[d.getDay()].slice(0, 3)} ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
  const count = n => `${n.toLocaleString("en").replace(/,/g, " ")} photo${n === 1 ? "" : "s"}`;
  const keyOf = { year: t => new Date(t).getFullYear(), month: t => { const d = new Date(t); return d.getFullYear() * 12 + d.getMonth(); },
                  day: t => { const d = new Date(t); return (d.getFullYear() * 12 + d.getMonth()) * 32 + d.getDate(); } };
  function groups(photos, head, time) {
    const out = []; let k = null;
    for (const p of photos) { const q = keyOf[head](time(p)); if (q !== k) out.push({ key: k = q, t: time(p), photos: [] }); out[out.length - 1].photos.push(p); }
    return out;
  }

  // Photos in rows with headings. squares: tiles cropped to squares in columns; else each in its own shape, the rows
  // filled to the width. Days of a few photos share a row, side by side: a heading and a row each left the page empty
  function flow(photos, W, step, o) {
    const H0 = step.size, gap = H0 < 60 ? 2 : H0 < 100 ? 3 : 6, time = o.trash ? p => p.deleted : p => p.t;
    const cols = Math.max(2, Math.round((W + gap) / (H0 + gap))), S = o.squares ? (W - gap * (cols - 1)) / cols : H0;
    const wide = p => o.squares ? S : p.ar * H0;
    const bands = [], byId = new Map(), order = [];
    const big = o.compact ? 40 : 46;
    let y = 0, x = 0, band = null, month = null;
    const all = groups(photos, step.head, time);
    const perMonth = new Map(); for (const p of photos) { const k = keyOf.month(time(p)); perMonth.set(k, (perMonth.get(k) || 0) + 1); }
    for (const g of all) {
      const m = keyOf.month(g.t), newMonth = step.head === "day" && m !== month && !o.trash;
      const natural = g.photos.reduce((s, p) => s + wide(p) + gap, -gap), need = Math.max(natural, 118);
      month = m;
      if (!(band && band.open && !newMonth && step.head === "day" && x + need <= W)) {
        y = band ? band.y + band.h + (step.head === "day" ? 18 : 14) : 0; x = 0;
        band = { y, h: 0, tiles: [], heads: [], open: natural <= W };
        bands.push(band);
        if (newMonth) { band.heads.push({ x: 0, y: y + 26, big: true, text: monthName(g.t), sub: count(perMonth.get(m)) }); band.top = big; } else band.top = 0;
      }
      let ty = band.y + band.top;
      if (step.head === "day") {
        band.heads.push({ x, y: ty + 17, text: o.trash ? `${Lib.daysLeft(g.photos[0])} days left` : dayName(g.t), sub: g.photos.length > 1 ? String(g.photos.length) : "", max: need });
        ty += 28;
      } else { band.heads.push({ x: 0, y: ty + 24, big: true, text: step.head === "year" ? String(g.key) : monthName(g.t), sub: count(g.photos.length) }); ty += big - 8; }
      let row = [], rw = 0;
      const put = (last) => {
        const inner = rw - gap * row.length, room = W - gap * (row.length - 1);
        const k = o.squares ? 1 : last && inner < room * .7 ? 1 : room / inner, h = S * k;
        let tx = x;
        for (const p of row) { const w = wide(p) * k, t = { p, x: tx, y: ty, w, h }; band.tiles.push(t); byId.set(p.id, t); order.push(t); tx += w + gap; }
        ty += h + gap; row = []; rw = 0;
      };
      // Own shapes: a group's rows share its photos evenly, a little larger or smaller, so none is left alone on the last
      const rows = Math.max(1, Math.round(natural / W)), share = natural / rows; let sum = 0, done = 0;
      for (const p of g.photos) {
        const w = wide(p) + gap;
        if (row.length && (o.squares ? row.length === cols : done < rows - 1 && sum + w / 2 > share * (done + 1))) { put(false); done++; }
        row.push(p); rw += w; sum += w;
      }
      if (row.length) put(true);
      band.h = Math.max(band.h, ty - gap - band.y);
      x += need + 26;
    }
    return { bands, byId, order, height: band ? band.y + band.h + 24 : 0, small: H0 < 100, months: marks(photos, byId, time) };
  }

  // The year page's cards and the month page's few chosen photos ("levels")
  const some = (a, n) => Array.from({ length: Math.min(n, a.length) }, (_, i) => a[Math.floor((i + .5) * a.length / Math.min(n, a.length))]);
  function years(photos, W) {
    const cols = W > 820 ? 3 : W > 480 ? 2 : 1, gap = 16, w = (W - gap * (cols - 1)) / cols, h = w * (cols === 1 ? .56 : .68);
    const bands = [], byId = new Map(), order = [];
    groups(photos, "year", p => p.t).forEach((g, i) => {
      if (i % cols === 0) bands.push({ y: (h + gap) * i / cols, h, tiles: [], heads: [] });
      const band = bands[bands.length - 1], covers = groups(g.photos, "month", p => p.t).map(m => some(m.photos, 1)[0]);
      const t = { p: covers[Math.floor(covers.length / 2)], covers, x: (i % cols) * (w + gap), y: band.y, w, h, round: 12, title: String(g.key), sub: count(g.photos.length) };
      band.tiles.push(t); order.push(t);
      for (const p of g.photos) byId.set(p.id, t);
    });
    const last = bands[bands.length - 1];
    return { page: "years", bands, byId, order, height: last ? last.y + last.h + 24 : 0, months: marks(photos, byId, p => p.t) };
  }
  function months(photos, W, o) {
    const gap = 6, cols = Math.max(3, Math.min(7, Math.round(W / 170))), s = (W - gap * (cols - 1)) / cols, byId = new Map(), bands = [], order = [];
    let y = 0;
    for (const g of groups(photos, "month", p => p.t)) {
      const chosen = some(g.photos, 1 + (cols - 2) * 2), top = o.compact ? 32 : 38, two = chosen.length > 1;
      const band = { y, h: top + s * 2 + gap, tiles: [], heads: [{ x: 0, y: y + 24, big: true, text: monthName(g.t), sub: count(g.photos.length) }] };
      chosen.forEach((p, i) => {
        const k = i - 1, t = i ? { p, x: (2 + (k >> 1)) * (s + gap), y: y + top + (k % 2) * (s + gap), w: s, h: s } : { p, x: 0, y: y + top, w: s * 2 + gap, h: s * 2 + gap };
        if (two && i === chosen.length - 1 && g.photos.length > chosen.length) t.more = g.photos.length - chosen.length;
        band.tiles.push(t); order.push(t);
      });
      for (const p of g.photos) byId.set(p.id, band.tiles[chosen.indexOf(p)] || band.tiles[0]);
      bands.push(band); y += band.h + 26;
    }
    return { page: "months", bands, byId, order, height: y, months: marks(photos, byId, p => p.t) };
  }

  // Each month's place on the page, for the scrubber
  function marks(photos, byId, time) {
    return groups(photos, "month", time).map(g => ({ key: g.key, year: Math.floor(g.key / 12), month: g.key % 12, text: monthName(g.t), count: g.photos.length,
                                                     p: g.photos[Math.floor(g.photos.length / 2)], y: byId.get(g.photos[0].id).y }));
  }
  const make = (photos, W, step, o) => step.page === "years" ? years(photos, W) : step.page === "months" ? months(photos, W, o) : flow(photos, W, step, o);
  return { SMOOTH, LEVELS, MONTHS, make, monthName, dayName, count };
})();
