// What Control's pages are made of (#5727, #5729): a box, a button and a list of names to pick from.
import { tap } from "./studioknob.js";
import { libs } from "./studiolibs.js";
import { arm, live } from "./studiolive.js";

export const div = (cls, html = "") => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html; return e; };
export function btn(words, f, cls = "") {
  const b = document.createElement("button");
  b.className = "sc-btn" + (cls ? " " + cls : "");
  b.textContent = words;
  tap(b, f);
  return b;
}
// A level from −48 dB to 0 dB, its colours where Studio's meter changes: the top 6 dB, and 0 dB, where the sound clips
// (flat: it lies on its side)
export function meter(flat = false) {
  const el = div("sc-meter" + (flat ? " flat" : ""), "<i></i>");
  el.draw = peak => {
    const off = `${(100 - libs.Mix.meter(peak) * 100).toFixed(1)}%`;
    el.firstChild.style.clipPath = flat ? `inset(0 ${off} 0 0)` : `inset(${off} 0 0 0)`;
  };
  return el;
}
// An audio track's Arm (#5767): lit red while its input is open for a take
export function armer(id) {
  const is = () => live.parts.transport?.armed === id;
  const b = btn("Arm", () => arm(id, !is()), "sc-arm");
  b.draw = () => { b.classList.toggle("on", is()); b.setAttribute("aria-pressed", String(is())); };
  return b;
}
// A list of names to pick from, the one in use lit (near: the closest to a sound turned since)
export function names(cls, list, pick) {
  const box = div(cls);
  list.forEach((n, i) => box.append(btn(n, () => pick(i))));
  box.mark = (on, near = -1) => [...box.children].forEach((b, i) => {
    b.classList.toggle("on", i === on);
    b.classList.toggle("near", i === near);
    b.setAttribute("aria-pressed", String(i === on));
  });
  return box;
}
