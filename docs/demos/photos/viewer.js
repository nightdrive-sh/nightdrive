// A photo open: it grows out of its tile and goes back into it. Two places for it (Viewer.kind): "window" fills the whole
// app window, its buttons fading while the pointer rests; "pane" keeps the sidebar and has a strip of the photos around
// it at the bottom. One canvas draws the photo at a rectangle; zoom and pan only change the rectangle.
"use strict";
const Viewer = (() => {
  const $ = id => document.getElementById(id), root = $("viewer"), stage = $("stage"), g = stage.getContext("2d"), strip = $("strip"), sg = strip.getContext("2d");
  const V = { kind: "window", open: false, info: false, p: null, onChange() {} };
  let list = [], zoom = 1, cx = 0, cy = 0, anim = null, dirty = false, big = null, W = 0, H = 0, idle = 0, sharpen = 0, stripX = null;
  const ease = t => 1 - Math.pow(1 - t, 3), lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  // The room for the photo: all of the stage in a window of its own, a margin in the pane
  function fit(p) { const m = V.kind === "pane" ? 14 : 0, k = Math.min((W - m * 2) / p.w, (H - m * 2) / p.h); return { w: p.w * k, h: p.h * k }; }
  const full = p => p.w / (window.devicePixelRatio || 1) / fit(p).w;             // the zoom that shows it pixel for pixel
  function rect(p) { const f = fit(p), w = f.w * zoom, h = f.h * zoom; return { x: W / 2 + cx - w / 2, y: H / 2 + cy - h / 2, w, h }; }
  function hold() { const f = fit(V.p), mx = Math.max(0, (f.w * zoom - W) / 2), my = Math.max(0, (f.h * zoom - H) / 2); cx = clamp(cx, -mx, mx); cy = clamp(cy, -my, my); }
  // The picture as sharp as it is shown, drawn again once a zoom has settled
  function picture(p, z = 1) {
    const d = window.devicePixelRatio || 1, w = Math.round(Math.min(4200, p.w, fit(p).w * z * d));
    if (big && big.p === p && big.c.width >= w * .98) return big.c;
    const c = document.createElement("canvas"); c.width = Math.max(2, w); c.height = Math.max(2, Math.round(w / p.ar)); Scenes.draw(c.getContext("2d"), c.width, c.height, p);
    big = { p, c }; return c;
  }
  function size() {
    const r = stage.parentElement.getBoundingClientRect(), d = window.devicePixelRatio || 1; W = r.width; H = r.height;
    stage.width = Math.round(W * d); stage.height = Math.round(H * d); strip.width = Math.round(strip.clientWidth * d); strip.height = Math.round(strip.clientHeight * d); dirty = true;
  }

  function open(p, photos) {
    list = photos; V.p = p; V.open = true; zoom = 1; cx = cy = 0; stripX = null;
    const from = Grid.rectOf(p.id);
    document.getElementById("app").classList.add("viewing"); root.classList.remove("closing"); say(); size(); picture(p); wake();
    const o = stage.getBoundingClientRect(); Grid.hidden = p.id; Grid.draw();
    anim = { kind: "open", t0: performance.now(), ms: 300, from: from ? { x: from.x - o.left, y: from.y - o.top, w: from.w, h: from.h } : { x: W / 2 - 60, y: H / 2 - 45, w: 120, h: 90 } };
  }
  function close() {
    if (!V.open) return;
    V.open = false; Grid.pick(V.p.id); root.classList.add("closing");
    const to = Grid.rectOf(V.p.id), o = stage.getBoundingClientRect(), now = zoomed() ? rect(V.p) : null; Grid.hidden = V.p.id;
    anim = { kind: "close", t0: performance.now(), ms: 260, now, from: to ? { x: to.x - o.left, y: to.y - o.top, w: to.w, h: to.h } : { x: W / 2 - 40, y: H / 2 - 30, w: 80, h: 60 },
             done() { Grid.hidden = null; Grid.draw(); document.getElementById("app").classList.remove("viewing"); root.classList.remove("closing"); } };
    V.onChange();
  }
  const zoomed = () => zoom > 1.001;
  function go(d) {
    const i = list.indexOf(V.p), q = list[i + d]; if (!q || !V.open) return;
    turn(q, d);
  }
  function turn(q, d, gone) {
    const old = { p: V.p, c: gone || (big && big.p === V.p) ? big.c : Thumbs.now(V.p).c, r: rect(V.p) }; V.p = q; zoom = 1; cx = cy = 0; Grid.hidden = q.id; Grid.pick(q.id);
    // Keys held down: no slide, the photos just change
    const quick = anim && anim.kind === "turn"; picture(q); anim = quick ? null : { kind: "turn", d, old, gone, t0: performance.now(), ms: gone ? 260 : 220 };
    say(); dirty = true;
  }
  // The open photo went away (deleted, moved out of this view): it shrinks and the next one takes its place
  function removed(photos) {
    const i = list.indexOf(V.p); list = photos;
    const next = list[Math.min(i, list.length - 1)]; if (!next) { close(); return; }
    turn(next, 1, true);
  }
  function zoomTo(z, x = W / 2, y = H / 2, smooth = true) {
    z = clamp(z, 1, Math.max(4, full(V.p) * 2)); const k = z / zoom, from = { zoom, cx, cy };
    cx = (x - W / 2) * (1 - k) + cx * k; cy = (y - H / 2) * (1 - k) + cy * k; zoom = z; hold();
    if (smooth) anim = { kind: "zoom", from, to: { zoom, cx, cy }, t0: performance.now(), ms: 200 };
    root.classList.toggle("zoomed", zoomed()); clearTimeout(sharpen); sharpen = setTimeout(() => { if (V.open) picture(V.p, zoom); dirty = true; }, 240); dirty = true; label();
  }
  function label() { $("zoomlabel").textContent = zoomed() ? Math.round(zoom / full(V.p) * 100) + " %" : "Fit"; }

  function say() {
    const p = V.p, d = new Date(p.t), two = v => String(v).padStart(2, "0"), wd = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][d.getDay()];
    const day = `${d.getDate()} ${Layout.MONTHS[d.getMonth()]} ${d.getFullYear()}`, time = `${two(d.getHours())}:${two(d.getMinutes())}`;
    $("vtitle").textContent = `${day}, ${time}`; $("vsub").textContent = `${(list.indexOf(p) + 1).toLocaleString("en").replace(",", " ")} of ${Layout.count(list.length)}`;
    const place = p.folder || "Pictures", rows = [["Taken", `${wd} ${day}<br>${time}`], ["Camera", p.scene === "shot" || p.scene === "wall" ? "" : `${p.camera}<br><i>${p.lens}</i>`],
      ["Size", `${p.w} × ${p.h}<br><i>${(p.w * p.h / 1e6).toFixed(1)} MP · ${p.mb.toFixed(1)} MB</i>`], ["Folder", `<a data-act="gofolder">${Desk.icon("folder", 14)}${place}</a><i class="path">~/Pictures/${p.folder ? p.folder + "/" : ""}${p.name}</i>`]];
    $("info").innerHTML = `<h3>${p.name}</h3>` + rows.filter(r => r[1]).map(r => `<dl><dt>${r[0]}</dt><dd>${r[1]}</dd></dl>`).join("")
      + `<div class="btns"><button class="btn" data-act="files">${Desk.icon("external-link", 13)}Open in Files</button><button class="btn" data-act="copy">${Desk.icon("copy", 13)}Copy</button></div>`;
    root.classList.remove("zoomed"); label(); V.onChange();
  }
  function toggleInfo(on = !V.info) {
    V.info = on; root.classList.toggle("withinfo", on); const t0 = performance.now();
    (function grow() { size(); if (V.open) hold(); if (performance.now() - t0 < 260) requestAnimationFrame(grow); })();
  }
  function wake() { root.classList.remove("idle"); clearTimeout(idle); idle = setTimeout(() => { if (V.kind === "window" && !root.querySelector(".vbar:hover")) root.classList.add("idle"); }, 2200); }

  // --- Drawing ---
  function put(img, r, a = 1, clip) {
    g.save(); g.globalAlpha = a; if (clip) { g.beginPath(); g.roundRect(clip.x, clip.y, clip.w, clip.h, clip.r); g.clip(); } g.drawImage(img, r.x, r.y, r.w, r.h); g.restore();
  }
  // The photo between its tile and its place: a cropped tile opens to the whole photo on the way
  function between(img, tile, r, e, p) {
    const k = Math.max(tile.w / p.w, tile.h / p.h), c = { w: p.w * k, h: p.h * k }; c.x = tile.x + (tile.w - c.w) / 2; c.y = tile.y + (tile.h - c.h) / 2;
    const m = (a, b) => ({ x: lerp(a.x, b.x, e), y: lerp(a.y, b.y, e), w: lerp(a.w, b.w, e), h: lerp(a.h, b.h, e) });
    put(img, m(c, r), 1, { ...m(tile, r), r: 5 * (1 - e) });
  }
  function frame(now) {
    requestAnimationFrame(frame);
    if (!(V.open || anim) || !(dirty || anim)) return;
    dirty = false; const d = window.devicePixelRatio || 1; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
    const p = V.p, a = anim, e = a ? ease(clamp((now - a.t0) / a.ms, 0, 1)) : 1, img = big && big.p === p ? big.c : Thumbs.now(p).c;
    root.style.setProperty("--shade", a && a.kind === "open" ? e : a && a.kind === "close" ? 1 - e : 1);
    if (!a) put(img, rect(p));
    else if (a.kind === "open") between(img, a.from, rect(p), e, p);
    else if (a.kind === "close") between(img, a.from, a.now || rect(p), 1 - e, p);
    else if (a.kind === "zoom") { const z = [zoom, cx, cy]; zoom = lerp(a.from.zoom, a.to.zoom, e); cx = lerp(a.from.cx, a.to.cx, e); cy = lerp(a.from.cy, a.to.cy, e); put(img, rect(p)); [zoom, cx, cy] = z; }
    else {
      const r = rect(p), o = a.old.r;
      if (a.gone) { const k = 1 - .45 * e; put(a.old.c, { x: o.x + o.w * (1 - k) / 2, y: o.y + o.h * (1 - k) / 2 + 60 * e, w: o.w * k, h: o.h * k }, 1 - e); put(img, { ...r, x: r.x + (1 - e) * 90 }, e); }
      else { put(a.old.c, { ...o, x: o.x - a.d * e * (W * .35) }, 1 - e); put(img, { ...r, x: r.x + a.d * (1 - e) * (W * .35) }, e); }
    }
    if (V.kind === "pane") film(now);
    if (a && e >= 1) { anim = null; dirty = true; if (a.done) a.done(); }
  }
  function film() {
    const w = strip.clientWidth, h = strip.clientHeight, d = window.devicePixelRatio || 1, i = list.indexOf(V.p), s = 44; if (!w) return;
    stripX = stripX === null ? i : stripX + (i - stripX) * .22; if (Math.abs(stripX - i) > .01) dirty = true; else stripX = i;
    sg.setTransform(d, 0, 0, d, 0, 0); sg.clearRect(0, 0, w, h); const n = Math.ceil(w / s / 2) + 1, c = Math.round(stripX);
    for (let j = Math.max(0, c - n); j <= Math.min(list.length - 1, c + n); j++) {
      const q = list[j], near = Math.max(0, 1 - Math.abs(j - stripX)), ww = 38 + near * 18, x = w / 2 + (j - stripX) * s + Math.sign(j - stripX) * Math.min(1, Math.abs(j - stripX)) * 12 - ww / 2, hh = 44 + near * 6, y = (h - hh) / 2;
      const t = Thumbs.get(q, 72); sg.save(); sg.globalAlpha = .55 + near * .45; sg.beginPath(); sg.roundRect(x, y, ww, hh, 4); sg.clip(); sg.fillStyle = Scenes.tone(q); sg.fillRect(x, y, ww, hh);
      if (t) { const k = Math.max(ww / t.c.width, hh / t.c.height); sg.drawImage(t.c, x + (ww - t.c.width * k) / 2, y + (hh - t.c.height * k) / 2, t.c.width * k, t.c.height * k); }
      sg.restore();
    }
    if (Thumbs.work()) dirty = true;
  }
  requestAnimationFrame(frame);

  // --- The pointer ---
  let slide = 0, slideAt = 0;
  stage.addEventListener("wheel", e => {
    e.preventDefault(); const r = stage.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    // A swipe sideways turns the photo (once for a swipe), as two fingers do; the wheel and a pinch zoom
    if (!e.ctrlKey && !zoomed() && Math.abs(e.deltaX) > Math.abs(e.deltaY)) { if (e.timeStamp - slideAt > 260) slide = 0; const was = slide; slide += e.deltaX; slideAt = e.timeStamp; if (Math.abs(was) < 60 && Math.abs(slide) >= 60) go(Math.sign(slide)); return; }
    if (zoomed() && !e.ctrlKey && e.deltaX) { cx -= e.deltaX; cy -= e.deltaY; hold(); dirty = true; return; }
    anim = null; zoomTo(zoom * Math.exp(-clamp(e.deltaY, -60, 60) * (e.ctrlKey ? .012 : .004)), x, y, false);
  }, { passive: false });
  stage.addEventListener("dblclick", e => { const r = stage.getBoundingClientRect(); zoomTo(zoomed() ? 1 : Math.max(2, full(V.p)), e.clientX - r.left, e.clientY - r.top); });
  stage.addEventListener("pointerdown", e => {
    if (e.button) return;
    if (!zoomed()) { Drag.maybe(e, () => [V.p]); return; }
    stage.setPointerCapture(e.pointerId); let x = e.clientX, y = e.clientY; anim = null;
    const mv = f => { cx += f.clientX - x; cy += f.clientY - y; x = f.clientX; y = f.clientY; hold(); dirty = true; };
    stage.addEventListener("pointermove", mv); stage.addEventListener("pointerup", () => stage.removeEventListener("pointermove", mv), { once: true });
  });
  strip.addEventListener("click", e => { const r = strip.getBoundingClientRect(), d = Math.round((e.clientX - r.left - r.width / 2) / 44); if (d) go(d); });
  root.addEventListener("pointermove", wake);
  new ResizeObserver(() => { if (V.open) { size(); hold(); } }).observe(stage.parentElement);
  return Object.assign(V, { openPhoto: open, close, go, removed, toggleInfo, zoomIn: () => zoomTo(zoom * 1.5), zoomOut: () => zoomTo(zoom / 1.5), zoomFit: () => zoomTo(zoomed() ? 1 : Math.max(2, full(V.p))),
                            zoomTo: z => zoomTo(z), zoomed, wake, say, refresh: () => { say(); size(); } });
})();
