// "New version available · Reload": the page's files on the computer are newer than this page's (app.js). A pill of its
// own over every view, not in the bar, which a phone's views hide and whose buttons moved it about (#4377). It floats
// (#6129), as the page's toast does: nothing makes room for it or moves as it comes and goes. It is at the top, in the
// middle of the view, under the bars there (the top bar, a view's head, an open message's) and a name under them, on
// the narrowest phone too, so it covers none of their buttons and words. What scrolls goes under it.
// Not while a sheet is open: what is written in one has no place to be kept in; nor over a phone's side panel. The page comes back where it was
// (returnto.js).
import { beforeReload } from "./notepage.js";
import { goReload } from "./reload.js";

const GAP_PX = 8;
const LOOK_MS = 400;           // while it shows: what is under it changes in many ways (a page that slides in, a title that wraps)
const STUCK_MS = 10000;        // a reload that didn't come (no connection) can be asked for again
const BARS = ".top, .vhead, .af-head, .dhead, .tp-bar, .ihead, .nhead, .nconf, .rc-head, .ra-bar, .sc-head, .pd-now-head, .tp-segs";
const NAMES = ".tp-title, .ra-page h1, .pd-who h3";       // by their words: they may leave the middle free

let web = null, timer = 0;
const pill = document.createElement("button");
pill.className = "update";
pill.innerHTML = '<span>New version<span class="long"> available</span></span><b>Reload</b>';
pill.hidden = true;
pill.addEventListener("click", async () => {
  if (pill.disabled) return;
  pill.disabled = true;             // one press: a second would find the page on its way, its history at the start
  setTimeout(() => { pill.disabled = false; }, STUCK_MS);
  await beforeReload().catch(() => {});      // what wasn't saved is on the device (notedraft.js)
  await goReload(web);
});
document.body.append(pill);

// What it stands over: the drawer, the view on top, or the page
const under = () => document.querySelector("body > .askscrim .askview")
  || [...document.querySelectorAll("body > .detail:not(.leaving)")].at(-1) || document.querySelector(".left");

const seen = el => !el.closest(".vs-ghost, .leaving") && el.checkVisibility({ visibilityProperty: true });
function wordsOf(el) {
  const r = document.createRange();
  r.selectNodeContents(el);
  return [...r.getClientRects()];
}

function place() {
  const at = under(), view = at.getBoundingClientRect(), w = pill.offsetWidth, h = pill.offsetHeight;
  if (!w || !view.width) return;
  const middle = Math.max(w / 2 + GAP_PX, Math.min(innerWidth - w / 2 - GAP_PX, view.left + view.width / 2));
  const taken = [document.querySelector(".top"), ...at.querySelectorAll(BARS)].filter(el => el && seen(el)).map(el => el.getBoundingClientRect())
    .concat([...at.querySelectorAll(NAMES)].filter(seen).flatMap(wordsOf))
    .filter(r => r.width && r.height && r.left < middle + w / 2 + GAP_PX && r.right > middle - w / 2 - GAP_PX).sort((a, b) => a.top - b.top);
  // its own place in app.css, the screen's top below the notch, is the first; each thing in its way takes it under itself
  let top = pill.offsetTop;
  for (const r of taken) if (r.top < top + h + GAP_PX && r.bottom > top - GAP_PX) top = r.bottom + GAP_PX;
  pill.style.left = `${Math.round(middle)}px`;
  pill.style.setProperty("--down", `${Math.round(top - pill.offsetTop)}px`);
}

// on: the state's `web` is another than this page's; version: the state's
export function offer(on, version) {
  web = version;
  if (on === !pill.hidden) return;
  pill.hidden = !on;
  clearInterval(timer);
  if (!on) return;
  pill.style.transition = "none";      // in its place at once, not down over the bars
  place();
  void pill.offsetWidth;
  pill.style.transition = "";
  timer = setInterval(() => { if (document.visibilityState === "visible") place(); }, LOOK_MS);
}
addEventListener("resize", () => { if (!pill.hidden) place(); });
