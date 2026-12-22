// What Control's pages are made of (#5727, #5729): a box, a button and a list of names to pick from.
import { tap } from "./studioknob.js";

export const div = (cls, html = "") => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html; return e; };
export function btn(words, f, cls = "") {
  const b = document.createElement("button");
  b.className = "sc-btn" + (cls ? " " + cls : "");
  b.textContent = words;
  tap(b, f);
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
