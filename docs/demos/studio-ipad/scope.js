// The synth's picture over its knobs: Studio's SoundScope.qml and CurveHandles.qml for fingers. One note from the key
// going down to its tail, the picked row's curve over it with points to drag, each finger its own point.
"use strict";
const ScopeView = (() => {
  const TOTAL = 4, HOLD = 2;      // seconds, as SoundScope.qml
  const PAD = 14;                 // room for a point at the picture's edge
  const REACH = 44;               // px from a point that still takes it
  const SLOP = 4;

  // o: { mapped() the sound, row() the picked row, apply(changes), say(words) }
  function make(o) {
    const el = document.createElement("div");
    el.className = "scope";
    el.innerHTML = `<canvas></canvas><div class="say"></div>`;
    const cv = el.firstChild, ctx = cv.getContext("2d"), say = el.lastChild;
    const drags = new Map();      // pointerId → { p, m, x, y, wayX, wayY, let_go }
    let key = "";
    const size = () => ({ W: el.clientWidth - PAD * 2, H: el.clientHeight - PAD * 2 });
    const Y = (v, H) => H - Scope.TOP - v * (H - Scope.TOP * 2);
    const places = () => {
      const { W, H } = size(), m = o.mapped(), id = o.row().id;
      return Handles.points(id).map(p => ({ p, a: Handles.at(id, p.id, m, TOTAL, HOLD) })).filter(x => x.a)
        .map(({ p, a }) => ({ p, x: PAD + a.t / TOTAL * W, y: PAD + Y(a.v, H) }));
    };
    el.draw = () => {
      const { W, H } = size(), m = o.mapped(), row = o.row();
      const now = [W, H, row.id, JSON.stringify(m), [...drags.values()].map(d => d.p.id)].join();
      if (now === key || W < 20 || H < 20) return;
      key = now;
      const dpr = window.devicePixelRatio || 1;
      cv.width = el.clientWidth * dpr; cv.height = el.clientHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, PAD * dpr, PAD * dpr);
      const line = (pts, n) => { ctx.beginPath(); for (let i = 0; i <= n; i++) ctx.lineTo(i / n * W, pts(i)); };
      ctx.strokeStyle = "rgba(201,189,211,.22)"; ctx.lineWidth = 1;
      for (const t of [0, HOLD]) { const x = Math.round(t / TOTAL * W) + 0.5; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
      const curve = Scope.hasCurve(row.id), ys = Scope.wave(m, W, H, TOTAL, HOLD);
      line(i => ys[i], ys.length - 1);
      ctx.strokeStyle = `rgba(192,113,235,${curve ? 0.45 : 0.75})`; ctx.stroke();
      if (!curve) return;
      if (row.id === "pitch") { ctx.strokeStyle = row.colour + "40"; ctx.beginPath(); ctx.moveTo(0, Y(0.5, H)); ctx.lineTo(W, Y(0.5, H)); ctx.stroke(); }
      const vs = Scope.curve(row.id, m, W, TOTAL, HOLD);
      line(i => Y(vs[i], H), vs.length - 1);
      ctx.strokeStyle = row.colour; ctx.lineWidth = 2.5; ctx.stroke();
      if (row.id !== "pitch") { ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.closePath(); ctx.fillStyle = row.colour + "1a"; ctx.fill(); }
      const live = [...drags.values()].map(d => d.p.id);
      for (const h of places()) {
        const on = live.includes(h.p.id);
        ctx.beginPath(); ctx.arc(h.x - PAD, h.y - PAD, on ? 13 : 9, 0, 7);
        ctx.fillStyle = on ? row.colour : "#16121b"; ctx.fill();
        ctx.strokeStyle = row.colour; ctx.lineWidth = 2.5; ctx.stroke();
      }
    };
    el.say = (words, strong) => { say.textContent = words; say.classList.toggle("strong", !!strong); };

    el.addEventListener("pointerdown", e => {
      if (e.button) return;
      e.preventDefault();
      const r = el.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      const taken = [...drags.values()].map(d => d.p.id);
      const near = places().filter(h => !taken.includes(h.p.id)).map(h => ({ ...h, d: Math.hypot(h.x - x, h.y - y) }))
        .sort((a, b) => a.d - b.d)[0];
      if (!near || near.d > REACH) return;
      const id = e.pointerId;
      const let_go = () => { if (!drags.delete(id)) return; Control.held.delete(let_go); Song.undo.end(); App.dirty(); };
      el.setPointerCapture(id);
      drags.set(id, { p: near.p, m: o.mapped(), x: e.clientX, y: e.clientY, wayX: 0, wayY: 0, let_go });
      Control.held.add(let_go);
      Song.undo.begin();
      o.say(Handles.words(o.row().id, near.p, o.mapped())); App.dirty();
    });
    el.addEventListener("pointermove", e => {
      const d = drags.get(e.pointerId);
      if (!d) return;
      const { W, H } = size(), dx = e.clientX - d.x, dy = e.clientY - d.y;
      // A way counts from where it went past the tremble, so a drag straight up leaves the time alone and nothing jumps
      if (!d.wayX && Math.abs(dx) > SLOP) d.wayX = Math.sign(dx) * SLOP;
      if (!d.wayY && Math.abs(dy) > SLOP) d.wayY = Math.sign(dy) * SLOP;
      const id = o.row().id;
      o.apply(Handles.moved(id, d.p.id, d.m, d.wayX ? (dx - d.wayX) / W * TOTAL : null,
                            d.wayY ? -(dy - d.wayY) / (H - Scope.TOP * 2) : null, TOTAL, HOLD));
      o.say(Handles.words(id, d.p, o.mapped())); App.dirty();
    });
    for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(n, e => drags.get(e.pointerId)?.let_go());
    return el;
  }
  return { make };
})();
