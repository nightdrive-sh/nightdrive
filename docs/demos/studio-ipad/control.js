// One control for a finger: a knob (drag up or down) or an upright slider, its name and value over it, where the finger
// doesn't cover them. Each follows its own pointer, so as many turn at once as there are fingers.
//   Control.make({ label, get, set, text, reset, centred, colour, stops, grip, big })
//     get() and set(v) in 0–1; text() its value in words; stops: how many steps it has; grip: "slider" whatever is picked
//   returns the element, with draw() to show the value as it now is
"use strict";
const Control = (() => {
  const opts = { grip: "slider", size: "m" };
  // Each size: the knob's and the slider's px, the least a cell is wide, and the drag from end to end for a knob
  // (160 px with the mouse in Studio's Knob.qml: a finger is coarser)
  const SIZES = {
    s: { dial: 64, high: 150, wide: 48, knobCell: 88, sliderCell: 76, travel: 180 },
    m: { dial: 92, high: 210, wide: 64, knobCell: 120, sliderCell: 98, travel: 220 },
    l: { dial: 124, high: 280, wide: 84, knobCell: 154, sliderCell: 124, travel: 260 },
  };
  const SLOP = 4;                 // px a finger may tremble before it is a drag
  const TWICE = 320;              // ms between the taps of a double tap
  const held = new Set();         // the controls under a finger, each as the function that lets go of it
  const clamp = v => Math.max(0, Math.min(1, v));
  let onTouch = () => {};         // app.js: the control last touched, for the large readout

  const R = 45, START = 225, SWEEP = 270;
  const at = v => { const a = (START + SWEEP * v - 90) * Math.PI / 180; return [50 + R * Math.cos(a), 50 + R * Math.sin(a)]; };
  function arc(from, to) {
    if (to < from) [from, to] = [to, from];
    if (to - from < 0.002) return "";
    const [x0, y0] = at(from), [x1, y1] = at(to);
    return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${R} ${R} 0 ${(to - from) * SWEEP > 180 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
  }
  const dots = n => Array.from({ length: n }, (_, i) => { const [x, y] = at(i / (n - 1)); return `<circle cx="${x}" cy="${y}" r="3.4"/>`; }).join("");

  function make(o) {
    const el = document.createElement("div");
    const slider = (o.grip || opts.grip) === "slider";
    el.className = "ctl " + (slider ? "slider" : "knob") + (o.centred ? " centred" : "");
    el.dataset.name = o.label;
    el.style.setProperty("--c", o.colour || "var(--primary)");
    el.innerHTML = `<div class="cn">${o.label}</div><div class="cv"></div>` + (slider
      ? `<div class="groove"><div class="fill"></div>${o.stops ? Array.from({ length: o.stops }, (_, i) => `<i style="bottom:${i / (o.stops - 1) * 100}%"></i>`).join("") : ""}<div class="grab"></div></div>`
      : `<svg class="dial" viewBox="0 0 100 100"><path class="tr" d="${arc(0, 1)}"/><path class="va"/><g class="st">${o.stops ? dots(o.stops) : ""}</g><line class="ti" x1="50" y1="14" x2="50" y2="31"/></svg>`);
    const value = el.querySelector(".cv"), groove = el.querySelector(".groove"), fill = el.querySelector(".fill"), grab = el.querySelector(".grab");
    const va = el.querySelector(".va"), ti = el.querySelector(".ti");
    let shown = null;
    el.draw = () => {
      const v = clamp(o.get()), words = o.text();
      if (shown === v + words) return;
      shown = v + words;
      value.textContent = words;
      if (slider) {
        grab.style.bottom = v * 100 + "%";
        fill.style.bottom = (o.centred ? Math.min(v, 0.5) : 0) * 100 + "%";
        fill.style.height = (o.centred ? Math.abs(v - 0.5) : v) * 100 + "%";
      } else {
        va.setAttribute("d", arc(o.centred ? 0.5 : 0, v));
        ti.setAttribute("transform", `rotate(${SWEEP * (v - 0.5)} 50 50)`);
      }
    };
    el.words = () => o.label + "  " + o.text();

    let id = null, y0 = 0, v0 = 0, moving = false, lastTap = 0, span = 1;
    const let_go = () => {
      if (id === null) return;
      id = null; held.delete(let_go);
      el.classList.remove("held");
      Song.undo.end(); App.dirty();
    };
    el.addEventListener("pointerdown", e => {
      if (id !== null || e.button) return;
      e.preventDefault();
      id = e.pointerId; el.setPointerCapture(id);
      held.add(let_go);
      el.classList.add("held");
      y0 = e.clientY; v0 = clamp(o.get()); moving = false;
      span = slider ? groove.clientHeight : SIZES[opts.size].travel;
      Song.undo.begin(); onTouch(el);
      if (e.timeStamp - lastTap < TWICE) { o.set(o.reset()); v0 = clamp(o.get()); lastTap = 0; } else lastTap = e.timeStamp;
      App.dirty();
    });
    el.addEventListener("pointermove", e => {
      if (e.pointerId !== id) return;
      if (!moving) {
        if (Math.abs(e.clientY - y0) < SLOP) return;
        moving = true; y0 = e.clientY; lastTap = 0;
        return;
      }
      const raw = v0 + (y0 - e.clientY) / span;
      // Past an end a knob takes a new hold there, so turning back answers at once; a slider's handle stays under the finger
      if (!slider && (raw < 0 || raw > 1)) { y0 = e.clientY; v0 = clamp(raw); }
      o.set(clamp(raw)); onTouch(el); App.dirty();
    });
    for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(n, e => { if (e.pointerId === id) let_go(); });
    return el;
  }

  // A tap, told from the pointer itself: Safari sends no click while another finger is down, and Mute is tapped with one
  // on a slider. The innermost control under the finger takes it (an effect's switch, not its tile)
  function tap(el, f) {
    let id = null, x = 0, y = 0;
    el.addEventListener("pointerdown", e => {
      if (e.button || e.tapTaken) return;
      e.tapTaken = true; id = e.pointerId; x = e.clientX; y = e.clientY;
    });
    el.addEventListener("pointercancel", e => { if (e.pointerId === id) id = null; });
    el.addEventListener("pointerup", e => {
      if (e.pointerId !== id) return;
      id = null;
      if (Math.hypot(e.clientX - x, e.clientY - y) < 14) f();
    });
  }

  // The cells of a page in as few lines as they fit: as even as they go, so eight are 8 or 4 + 4. A page then higher than
  // the screen gets smaller controls rather than a scroll, down to where a finger still turns them
  function lay(box, n) {
    const s = SIZES[opts.size], least = opts.grip === "slider" ? s.sliderCell : s.knobCell;
    const fit = Math.max(1, Math.floor(box.clientWidth / least));
    const lines = Math.ceil(n / fit), page = box.parentNode;
    size();
    box.style.gridTemplateColumns = `repeat(${Math.ceil(n / lines)}, minmax(0, 1fr))`;
    const over = Math.ceil((page.scrollHeight - page.clientHeight) / lines);
    if (over > 0) size(over);
  }
  function size(less = 0) {
    const s = SIZES[opts.size], r = document.documentElement.style;
    r.setProperty("--dial", Math.max(60, s.dial - less) + "px"); r.setProperty("--slh", Math.max(120, s.high - less) + "px"); r.setProperty("--slw", s.wide + "px");
  }
  // A page about to be drawn anew: what is under a finger is let go first, or its Undo step would never end
  const releaseAll = () => [...held].forEach(f => f());
  return { opts, make, tap, lay, size, releaseAll, held, clamp, touched: f => { onTouch = f; } };
})();
