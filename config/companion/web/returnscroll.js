// How far each box on the page was scrolled, and the words in its search fields, over the page's own Reload
// (returnto.js, #6129): the same for every view, by its element's classes, so a view needs nothing of its own for it.
// What is in a box comes a while after its view, so its scroll is tried until the box is long enough and stays there.
// A conversation read at its end isn't put anywhere: it opens at its end, newer lines and all (toend.js). A list under
// an open message or story, out of sight, gets its place as Back brings it into sight again.
// Not Maps: only the view comes back there, nothing of where on the map one was or what was looked for.
import { scrollsUnder } from "./pageslide.js";

const OUT = ".vs-ghost, .maps, .leaving, .scrim:not(.askscrim)";
const FIELDS = ".af-find input, .pd-find input";
const PASSING = new Set(["swiping", "on", "te-on"]);       // classes of a moment, or of where it is scrolled
const LOOK_MS = 60;
const STAYS = 5;               // looks in a row it stays where it was put: what comes over it later moved it
const SETTLE_MS = 10000;
const AT_END_PX = 40;          // as toend.js
const OWN = ["pointerdown", "wheel", "touchstart", "keydown"];

const shows = el => el.getClientRects().length > 0;
// An element as it is known in the next page: its classes, in which view, and which one of those alike
function name(el) {
  const own = x => x.localName + [...x.classList].filter(c => !PASSING.has(c)).map(c => "." + CSS.escape(c)).join("");
  const view = el.closest("body > .detail");
  const q = (view ? `.${CSS.escape(view.classList[1] || "detail")} ` : "") + own(el);
  return { q, n: alike(q).indexOf(el) };
}
const alike = q => [...document.querySelectorAll(q)].filter(el => !el.closest(OUT));
const find = ({ q, n }) => { try { return alike(q)[n]; } catch { return null; } };

export function spots() {
  // The next page has a conversation as the computer gives it, without the lines kept while it was read back (keptlines.js)
  for (const box of document.querySelectorAll(".te-box")) box.firstElementChild.dispatchEvent(new Event("nightdrive:unkept"));
  const scrolls = [], words = [];
  for (const el of document.body.querySelectorAll("*")) {
    if (!(el.scrollTop > 0) || el.matches("textarea") || el.closest(OUT)) continue;
    const thread = el.parentElement.classList.contains("te-box");
    if (thread && el.scrollHeight - el.scrollTop - el.clientHeight < AT_END_PX) continue;
    scrolls.push({ ...name(el), top: Math.round(el.scrollTop) });
  }
  for (const main of document.querySelectorAll(".af-main:not(.vs-ghost)")) {
    if (main.closest(OUT)) continue;
    for (const [el, top] of scrollsUnder(main)) if (!shows(el)) scrolls.push({ ...name(el), top: Math.round(top), under: true });
  }
  for (const el of document.querySelectorAll(FIELDS)) {
    if (el.value && shows(el) && !el.closest(OUT)) words.push({ ...name(el), value: el.value });
  }
  return { scrolls, words };
}

// Put as their elements come; stop(): the user went on by themselves
export function settle(scrolls, words, stop) {
  let own = false;
  const mine = () => { own = true; };
  for (const e of OWN) addEventListener(e, mine, { capture: true, passive: true });
  const under = scrolls.filter(s => s.under);
  let boxes = scrolls.filter(s => !s.under).map(s => ({ ...s, stayed: 0 }));
  const end = Date.now() + SETTLE_MS;
  const look = () => {
    if (own || stop()) boxes = [];
    boxes = boxes.filter(s => {
      const el = find(s);
      if (!el || !shows(el)) return true;
      const top = Math.min(s.top, el.scrollHeight - el.clientHeight);
      if (Math.abs(el.scrollTop - top) > 1) { el.scrollTop = top; s.stayed = 0; } else if (top === s.top) s.stayed++;
      return s.stayed < STAYS;
    });
    words = words.filter(w => {
      const el = find(w);
      if (!el || !shows(el)) return true;
      if (!el.value && el.matches(FIELDS)) { el.value = w.value; el.dispatchEvent(new Event("input", { bubbles: true })); }
      return false;
    });
    if ((boxes.length || words.length) && Date.now() < end) return void setTimeout(look, LOOK_MS);
    for (const e of OWN) removeEventListener(e, mine, { capture: true });
  };
  look();
  return () => under.forEach(later);
}

// Out of sight now, under what is open over it: its place as it is seen the next time
function later(s) {
  const el = find(s);
  if (!el) return;
  const seen = new ResizeObserver(() => {
    if (!el.clientHeight) return;
    seen.disconnect();
    settle([{ ...s, under: false }], [], () => false);
  });
  seen.observe(el);
}
