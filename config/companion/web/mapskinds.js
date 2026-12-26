// The services' buttons in Maps' empty search (#6036): the most used on this device first, about two rows of them, and
// More… for the rest. Which come first and how many fit is the window's own rule (shared/ServiceKinds.js); how often each
// has been picked stays here, in the page's store.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { data } from "./mapsdata.js";

// A server started before this file was shared hasn't got it: the buttons are then all there in kinds.json's order, as they
// were, rather than the whole page not loading (the home imports Maps)
const K = await import("./shared/ServiceKinds.js").catch(() => null);

const KEEP = "nightdrive.maps.kinds";
const used = () => { try { return JSON.parse(localStorage.getItem(KEEP)) || {}; } catch { return {}; } };
export function count(kind) {
  if (K) try { localStorage.setItem(KEEP, JSON.stringify(K.picked(used(), kind.id))); } catch { /* private: the usual order */ }
}

// The order is made as the search opens and holds until it closes, whatever is picked or comes from the computer meanwhile
let order = null, all = false;
export function close() { order = null; all = false; }
export function toggle() { all = !all; }

export function html(kinds) {
  if (!kinds.length) return "";          // kinds.json hasn't come yet
  const ids = kinds.map(k => k.id);
  order ??= K ? K.order(ids, used(), !!data.settings?.car) : ids;
  const chip = k => `<button class="pill" data-kind="${k.id}">${glyph(k.glyph)}<span>${esc(k.label)}</span></button>`;
  return `<div class="mv-kinds">${order.map(id => chip(kinds.find(k => k.id === id))).join("")}
    <button class="pill mv-more" data-kinds="more" aria-expanded="${all}"><span>${all ? "Less" : "More…"}</span></button></div>`;
}
// Which of them show, by their own widths where they are: called once they are on the page, and as its width changes
export function lay(box) {
  const el = box.querySelector(".mv-kinds");
  if (!el?.clientWidth) return;
  const more = el.querySelector(".mv-more"), chips = [...el.children].filter(e => e !== more);
  for (const e of [...chips, more]) e.hidden = false;
  const css = getComputedStyle(el), wide = el.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
  const of = e => e.getBoundingClientRect().width;
  const n = K ? K.fit(chips.map(of), of(more), wide, parseFloat(css.columnGap)) : chips.length;
  more.hidden = n === chips.length;
  if (!all) chips.forEach((e, i) => { e.hidden = i >= n; });
}
