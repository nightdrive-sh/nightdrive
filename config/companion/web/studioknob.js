// One control for a finger (#5727; the look and the grip Jari picked in docs/demos/studio-ipad): an upright slider, its
// name and value over it, where the finger doesn't cover them. Each follows its own pointer, so as many turn at once as
// there are fingers. A touch alone changes nothing, a drag starts from where the value is, a double tap puts it back.
//   slider({ label, colour, centred, stops, get, set, reset, text, touched })
//     get(), set(v) and reset() in 0–1; text() its value in words; stops: how many steps it has
//   returns the element, with draw() to show the value as it now is
import { esc } from "./api.js";
import { hold, release } from "./studiolive.js";

const HIGH = 210, LEAST = 120;  // the groove's px, and the least it shrinks to for the page to fit without a scroll
const WIDE = 98, NARROW = 78;   // the least a cell is wide, and on a phone
const PHONE = 600;
const SLOP = 4;                 // px a finger may tremble before it is a drag
const TWICE_MS = 320;           // between the taps of a double tap
const TAP_SLOP = 14;
const clamp = v => Math.max(0, Math.min(1, v));

const held = new Set();         // what is under a finger, each as the function that lets go of it
export const touching = () => held.size > 0;
// Another song, or a page about to be drawn anew: what is under a finger is let go first, or its step of Undo would
// never end, and the finger would go on turning what came in its place
export function releaseAll() { for (const f of [...held]) f(); }
// Takes hold for one finger; returns what lets go of it, once
export function grip(onEnd) {
  const end = () => { if (held.delete(end)) { onEnd(); release(); } };
  held.add(end);
  hold();
  return end;
}

export function slider(o) {
  const stops = Array.from({ length: o.stops || 0 }, (_, i) => `<i style="bottom:${i / (o.stops - 1) * 100}%"></i>`).join("");
  const el = control(o, `<div class="sc-groove"><div class="sc-fill"></div>${stops}<div class="sc-grab"></div></div>`, v => {
    grab.style.bottom = v * 100 + "%";
    fill.style.bottom = (o.centred ? Math.min(v, 0.5) : 0) * 100 + "%";
    fill.style.height = (o.centred ? Math.abs(v - 0.5) : v) * 100 + "%";
  }, () => groove.clientHeight);
  const [groove, fill, grab] = [".sc-groove", ".sc-fill", ".sc-grab"].map(c => el.querySelector(c));
  return el;
}

// The same as a round knob, dragged up and down: the mixer's Pan, where a column has no room for a second slider
export function knob(o) {
  const el = control(o, `<svg class="sc-dial" viewBox="0 0 100 100"><path class="tr" d="${arc(0, 1)}"/><path class="va"/><line x1="50" y1="14" x2="50" y2="31"/></svg>`, v => {
    turned.setAttribute("d", arc(o.centred ? 0.5 : 0, v));
    mark.setAttribute("transform", `rotate(${SWEEP * (v - 0.5)} 50 50)`);
  }, () => TRAVEL);
  const turned = el.querySelector(".va"), mark = el.querySelector("line");
  return el;
}
const TRAVEL = 220;             // px of drag from a knob's end to end
const SWEEP = 270, RADIUS = 45; // its arc: degrees, and in the drawing's 100
function arc(a, b) {
  const [from, to] = a < b ? [a, b] : [b, a];
  if (to - from < 0.002) return "";
  const at = v => { const r = (SWEEP * (v - 0.5) - 90) * Math.PI / 180; return `${(50 + RADIUS * Math.cos(r)).toFixed(2)} ${(50 + RADIUS * Math.sin(r)).toFixed(2)}`; };
  return `M${at(from)}A${RADIUS} ${RADIUS} 0 ${(to - from) * SWEEP > 180 ? 1 : 0} 1 ${at(to)}`;
}

// What both are: inside its picture, show(v) draws it at v, span() the px of drag from end to end
function control(o, inside, show, span) {
  const el = document.createElement("div");
  el.className = "sc-ctl";
  el.dataset.name = o.label;
  el.style.setProperty("--c", o.colour || "var(--primary)");
  el.setAttribute("role", "slider");
  el.setAttribute("aria-label", o.label);
  el.setAttribute("aria-valuemin", "0");
  el.setAttribute("aria-valuemax", "100");
  el.innerHTML = `<div class="sc-cn">${esc(o.label)}</div><div class="sc-cv"></div>${inside}`;
  const value = el.querySelector(".sc-cv");
  let shown = null;
  el.draw = () => {
    const v = clamp(o.get()), words = o.text();
    if (shown === v + words) return;
    shown = v + words;
    value.textContent = words;
    show(v);
    el.setAttribute("aria-valuenow", Math.round(v * 100));
    el.setAttribute("aria-valuetext", words);
  };
  const say = () => o.touched?.(o.label + "  " + o.text());

  let id = null, y0 = 0, v0 = 0, moving = false, lastTap = -1e4, letGo = null;
  el.addEventListener("pointerdown", e => {
    if (id !== null || e.button) return;
    e.preventDefault();
    id = e.pointerId;
    el.setPointerCapture(id);
    el.classList.add("held");
    letGo = grip(() => { id = null; el.classList.remove("held"); });
    y0 = e.clientY; v0 = clamp(o.get()); moving = false;
    if (e.timeStamp - lastTap < TWICE_MS) { o.set(o.reset()); v0 = clamp(o.get()); lastTap = -1e4; } else lastTap = e.timeStamp;
    say();
  });
  el.addEventListener("pointermove", e => {
    if (e.pointerId !== id) return;
    if (!moving) {
      if (Math.abs(e.clientY - y0) < SLOP) return;
      moving = true; y0 = e.clientY; lastTap = -1e4;
      return;
    }
    o.set(clamp(v0 + (y0 - e.clientY) / Math.max(1, span())));
    say();
  });
  for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(n, e => { if (e.pointerId === id) letGo(); });
  return el;
}

// A tap, told from the pointer itself: Safari sends no click while another finger is down, and a track or a preset is
// picked with one on a slider. A drag that scrolls the list it is in is no tap
export function tap(el, f) {
  let id = null, x = 0, y = 0;
  el.addEventListener("pointerdown", e => { if (!e.button) { id = e.pointerId; x = e.clientX; y = e.clientY; } });
  el.addEventListener("pointercancel", e => { if (e.pointerId === id) id = null; });
  el.addEventListener("pointerup", e => {
    if (e.pointerId !== id) return;
    id = null;
    if (Math.hypot(e.clientX - x, e.clientY - y) < TAP_SLOP) f();
  });
  // A keyboard's or a screen reader's press has no pointer (detail 0)
  el.addEventListener("click", e => { if (e.detail === 0) f(); });
}

// The controls of `box` in as few lines as they fit, as even as they go: eight are 8 or 4 + 4. A page then higher than
// its room gets shorter grooves rather than a scroll, down to where a finger still turns them. narrow: the least a cell
// is wide on a phone, for words longer than most
export function lay(box, page, narrow = NARROW) {
  const n = box.children.length;
  if (!n || !box.clientWidth) return;
  const least = innerWidth <= PHONE ? narrow : WIDE;
  const lines = Math.ceil(n / Math.max(1, Math.floor(box.clientWidth / least)));
  box.style.gridTemplateColumns = `repeat(${Math.ceil(n / lines)}, minmax(0, 1fr))`;
  page.style.setProperty("--slh", HIGH + "px");
  const over = Math.ceil((page.scrollHeight - page.clientHeight) / lines);
  if (over > 0) page.style.setProperty("--slh", Math.max(LEAST, HIGH - over) + "px");
}
