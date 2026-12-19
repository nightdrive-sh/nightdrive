// The top bar over every view (#4984). Tasks and Sessions open in the page's column, under the bar (app.js: ← in its
// corner, the computer in the middle, which opens the app's computers); Deck, Notes, Inbox, Ask Claude and a session's
// view (.detail) opened over the whole screen and hid it. Where the bar shows in a view (wider than a phone,
// viewbar.css) they now start under it instead, so every view has the same bar, still while its list scrolls: its ←
// leaves the view on top (a "leave" event on its element, which each view answers by closing itself, as ← out of
// Tasks goes home), and the view's own ← that meant the same is hidden there. A step back inside a view (Deck's album)
// keeps its own ←. On a phone the bar shows on the home only (viewhead.css, #4220), and nothing here changes it.
import { goHome } from "./home.js";

const bar = document.querySelector(".top");
const css = document.documentElement.style;

// The views open over the page, the last one on top; not one sliding off (viewslide.js leave): ← is the next one's
const views = () => [...document.querySelectorAll("body > .detail:not(.leaving)")];

// The bar's bottom edge, where a view starts (--bar): its height and the page's padding over it (the safe area, a new
// version's pill), the same whether the bar is in the page or held at the top (viewbar.css, #4994); its height alone is
// --barh. Hidden (a phone's view) it keeps the last, which viewbar.css doesn't use there.
function measure() {
  const h = bar.getBoundingClientRect().height;
  if (!h) return;
  css.setProperty("--barh", `${Math.round(h)}px`);
  css.setProperty("--bar", `${Math.round(parseFloat(getComputedStyle(document.body).paddingTop) + h)}px`);
}
const sizes = new ResizeObserver(measure);
sizes.observe(bar);
sizes.observe(document.body);      // body.stale's padding moves the bar down without resizing it

// body.in-view while a view is open: the bar's ← shows on the home too, as it has something to close
// (one sliding off too: the bar keeps its place till it has gone)
new MutationObserver(() => document.body.classList.toggle("in-view", !!document.querySelector("body > .detail")))
  .observe(document.body, { childList: true });

// The bar's ←: out of the view on top, or home from Tasks or Sessions
export function barBack() {
  const v = views().at(-1);
  if (v) v.dispatchEvent(new CustomEvent("leave"));
  else goHome();
}
