// Web kit: AppSidebar, AppNavRow, AppNavSection, AppPageHeader (config/companion/kit/README.md)
// The apps' frame (#4367): Tasks, Deck, Notes and Inbox are drawn in one, as the desktop's windows share the kit's
// AppSidebar and list head. The sidebar with the app's name at its top and its rows; beside it the head over the list:
// ← (out of the view, or a step back in it), the view's name with its count under it, and the view's actions at its
// end; then the list on the page's own ground. Where the view is narrower than its own width (a phone) the sidebar is a
// drawer from the left over the list: the head's sidebar button opens it, and so does a drag to the right that starts
// on the list (the screen's own left edge is the swipe back, swipe.js); a drag to the left, a tap beside it or a pick
// closes it. On a phone (PHONE) the view's name is the button instead, with a small chevron after it, and the sidebar's
// rows open as a menu over the whole screen under the head (#4378); a pick, the name again, ←, Esc or the swipe back
// close it (not the view). A view whose sidebar is its first page instead (Tasks, #6030) has no drawer nor menu: it says
// so with onNarrow and draws the rows itself. The looks are appframe.css's; only what goes in the rows and the list is each app's.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { linkMark } from "./viewhead.js";

const DECIDE_PX = 10;       // moved this far, the drag is the drawer's (sideways) or the list's scroll (up or down)
const EDGE_PX = 40;         // a press nearer the screen's left edge is the swipe back's, not the drawer's
const FLICK = 0.4;          // px/ms at let go: a flick opens or closes it however far it came
const CLOSE_PX = 60;        // a swipe to the right this far over the phone's menu closes it, as the swipe back would
// A phone: the title's menu instead of the drawer (viewhead.css's width, where the top bar hides too)
const PHONE = matchMedia("(max-width: 600px)");
const opens = new WeakMap();   // .af-app → its open(on), for Esc

// ← in a head: data-back, which the view acts on (one step back, or out of it)
export function backButton() {
  return `<button class="af-back" data-back aria-label="Back">${glyph("chevron-left")}</button>`;
}

// The frame's markup. title: the app's name over the sidebar; label: the sidebar's for a screen reader; back: the head's
// ← (Tasks' is the home's, viewhead.js); the mark of a lost connection follows the name (#5842, #5879); actions: the head's end
// (an add pill: .af-add); body: what goes under the head (.af-list, a page)
export function frameHtml({ title, label, back = backButton(), actions = "", body = '<div class="af-list"></div>', cls = "" }) {
  return `<div class="af-app${cls ? " " + cls : ""}">
  <nav class="af-side" aria-label="${esc(label)}"><div class="af-title">${esc(title)}</div><div class="af-rows"></div></nav>
  <div class="af-scrim"></div>
  <div class="af-main">
    <div class="af-head">
      ${back}
      <button class="af-menu" aria-label="${esc(label)}">${glyph("panel-left")}</button>
      <div class="af-names" aria-label="${esc(label)}"><div class="af-nm"><h2 class="af-name"></h2>${glyph("chevron-down", "af-chev")}${linkMark()}</div><div class="af-count"></div></div>
      ${actions}
    </div>
    ${body}
  </div></div>`;
}

// The frame's behaviour on root (.af-app): narrow under narrowPx (the drawer, closed whenever it changes), the
// sidebar's button and the scrim, the drag on list. Returns open(on) for the drawer: a pick in the sidebar closes it;
// open.measure() measures now rather than at the next frame, for a view that opens a page in the same turn it shows.
// onNarrow(narrow): the view shows the sidebar's rows as a page of its own when narrow: no drawer, no menu
export function frame(root, { narrowPx = 720, list = root.querySelector(".af-list"), onNarrow = null } = {}) {
  const side = root.querySelector(".af-side");
  const open = onNarrow ? () => {} : drawer(root, side, list);
  open.measure = () => {
    if (!root.clientWidth) return;       // hidden (Tasks behind the home): as wide as it last was, not wide
    const narrow = root.clientWidth < narrowPx;
    if (narrow === root.classList.contains("narrow")) return;
    // Without a transition: the first measure after the view mounts (a phone) turns the sidebar into the closed
    // drawer, which would otherwise slide out to the left as the view opens (#4375); a turned screen the same
    root.classList.add("still");
    root.classList.toggle("narrow", narrow);
    open(false);
    onNarrow?.(narrow);
    void side.offsetWidth;   // the closed place is taken before the transition comes back
    root.classList.remove("still");
  };
  new ResizeObserver(open.measure).observe(root);
  if (onNarrow) return open;
  root.addEventListener("click", e => {
    if (e.target.closest(".af-menu")) open(!root.classList.contains("drawer"));
    else if (e.target.closest(".af-scrim")) open(false);
  });
  titleMenu(root, open);
  return open;
}

// The phone's title menu (#4378): the name opens and closes it; while it is open ← closes it instead of leaving the
// view, and a press on it is its own, not the view's swipe back (swipe.js listens further out): a swipe to the right
// closes it. Taken before the view's own taps (capture), which never see these.
function titleMenu(root, open) {
  const names = root.querySelector(".af-names"), head = root.querySelector(".af-head");
  const menuOpen = () => PHONE.matches && root.classList.contains("drawer");
  const roles = () => {
    if (PHONE.matches) { names.setAttribute("role", "button"); names.tabIndex = 0; }
    else { names.removeAttribute("role"); names.removeAttribute("tabindex"); }
  };
  roles();
  PHONE.addEventListener("change", () => { open(false); roles(); });
  opens.set(root, open);
  root.addEventListener("click", e => {
    if (!PHONE.matches || !root.classList.contains("narrow")) return;
    const onName = e.target.closest(".af-names") && !e.target.closest(".vh-link");   // the mark's why is a tap of its own
    if (!onName && !(menuOpen() && e.target.closest(".af-back"))) return;
    e.stopPropagation();
    e.preventDefault();
    opens.get(root)(onName ? !menuOpen() : false);
  }, { capture: true });
  names.addEventListener("keydown", e => {
    if (PHONE.matches && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); names.click(); }
  });
  let t = null;
  root.addEventListener("touchstart", e => {
    t = null;
    if (!menuOpen() || head.contains(e.target)) return;
    e.stopPropagation();
    t = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
  }, { capture: true, passive: true });
  root.addEventListener("touchmove", e => {
    const p = e.touches[0];
    // sideways it is the menu's, not the page's scroll nor a browser's own back (Safari in a tab)
    if (t && p && Math.abs(p.clientX - t.x) > Math.abs(p.clientY - t.y)) e.preventDefault();
  }, { passive: false });
  root.addEventListener("touchend", e => {
    const p = e.changedTouches[0];
    if (t && p && p.clientX - t.x > CLOSE_PX && Math.abs(p.clientY - t.y) < p.clientX - t.x) opens.get(root)(false);
    t = null;
  });
}

// Esc closes an open title menu first, before a view's own Esc takes it out of the view
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !PHONE.matches) return;
  const root = [...document.querySelectorAll(".af-app.narrow.drawer")].find(r => r.isConnected && opens.has(r));
  if (!root) return;
  e.stopImmediatePropagation();
  e.preventDefault();
  opens.get(root)(false);
}, { capture: true });

// The name and the line under it in the head, both HTML (escaped by the caller), set only when they change: a redraw
// while the list scrolls stays light
export function setHead(root, name, count) {
  const n = root.querySelector(".af-name"), c = root.querySelector(".af-count");
  if (n.dataset.was !== name) { n.innerHTML = name; n.dataset.was = name; }
  if (c.dataset.was !== count) { c.innerHTML = count; c.dataset.was = count; }
}

// The drawer on a narrow screen: root gets .drawer while it is open. side: the sidebar; list: where a drag opens it
export function drawer(root, side, list) {
  const open = on => {
    root.classList.toggle("drawer", on);
    side.style.transform = "";
    // the phone's menu starts under the head, wherever the view's own parts (a search, Deck's page) put the rest
    const head = root.querySelector(".af-head");
    side.style.top = on && PHONE.matches ? `${head.offsetTop + head.offsetHeight + 10}px` : "";
    if (on && PHONE.matches) side.scrollTop = 0;
    root.querySelector(".af-names")?.setAttribute("aria-expanded", String(on && PHONE.matches));
  };
  let t = null;   // { x, y, at, on, opening, last: [x, at] } while a press is followed
  const width = () => side.getBoundingClientRect().width;
  const follow = (from, el) => {
    el.addEventListener("touchstart", e => {
      t = null;
      if (e.touches.length !== 1 || !root.classList.contains("narrow") || PHONE.matches) return;   // a phone's is a menu
      const p = e.touches[0];
      const opening = !root.classList.contains("drawer");
      if (opening && (from !== "list" || p.clientX < EDGE_PX)) return;
      t = { x: p.clientX, y: p.clientY, on: false, opening, last: [p.clientX, e.timeStamp], v: 0 };
    }, { passive: true });
    el.addEventListener("touchmove", e => {
      if (!t) return;
      const p = e.touches[0], dx = p.clientX - t.x, dy = p.clientY - t.y;
      if (!t.on) {
        if (Math.hypot(dx, dy) < DECIDE_PX) return;
        if (Math.abs(dx) <= Math.abs(dy) || (t.opening ? dx < 0 : dx > 0)) { t = null; return; }
        t.on = true;
        root.classList.add("dragging");
      }
      e.preventDefault();
      t.v = (p.clientX - t.last[0]) / Math.max(1, e.timeStamp - t.last[1]);
      t.last = [p.clientX, e.timeStamp];
      const w = width(), x = t.opening ? Math.min(0, dx - w) : Math.min(0, dx);
      side.style.transform = `translateX(${x}px)`;
    }, { passive: false });
    const end = e => {
      const s = t;
      t = null;
      if (!s?.on) return;
      root.classList.remove("dragging");
      const dx = s.last[0] - s.x, w = width();
      const opened = s.opening ? (e.type === "touchend" && (dx > w / 3 || s.v > FLICK))
                               : !(e.type === "touchend" && (-dx > w / 3 || s.v < -FLICK));
      open(opened);
    };
    el.addEventListener("touchend", end);
    el.addEventListener("touchcancel", end);
  };
  follow("list", list);
  follow("side", side);
  return open;
}
