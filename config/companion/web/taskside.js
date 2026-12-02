// The Tasks view's sidebar as the desktop window's (Sidebar.qml, #4198): Needs you, Running, Today and Upcoming, the
// projects under their heading with their own icons and colours (the pinned first, the rest folded under More when
// there are many), Done at the foot. Its rows and counts are Status.sources'.
// Beside the list where there is room (an iPad); on a phone a drawer from the left over the list: the list's sidebar
// button opens it, and so does a drag to the right that starts on the list (the screen's own left edge is the swipe
// back to the home's cards, swipe.js); a drag to the left, a tap beside it or a pick closes it.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";

const DECIDE_PX = 10;       // moved this far, the drag is the drawer's (sideways) or the list's scroll (up or down)
const EDGE_PX = 40;         // a press nearer the screen's left edge is the swipe back's, not the drawer's
const FLICK = 0.4;          // px/ms at let go: a flick opens or closes it however far it came

// The sidebar's rows; view: the one shown ({kind, id}); fold: More's {open, keep}
export function sideHtml(sources, view) {
  const out = [];
  let projects = false, foot = false;
  for (const s of sources) {
    if ((s.kind === "list" || s.kind === "more") && !projects) {
      projects = true;
      out.push(`<div class="ts-sec">Projects</div>`);
    }
    if (s.kind === "more") {
      out.push(`<button class="ts-sec ts-more" data-more="1">More${glyph(s.open ? "chevron-down" : "chevron-right")}</button>`);
      continue;
    }
    if (s.kind === "done" && !foot) { foot = true; out.push(`<div class="ts-gap"></div>`); }
    const id = s.kind === "list" ? s.id : s.kind;
    const on = view.kind === s.kind && (s.kind !== "list" || view.id === s.id);
    const tint = s.kind === "list" && s.tint ? `color:${s.tint}` : "";
    out.push(`<button class="ts-row tk-view${on ? " on" : ""}${s.kind === "needs" && s.count ? " needs" : ""}" data-view="${esc(id)}">
      ${glyph(s.glyph, "", tint)}<span>${esc(s.name)}</span><b>${s.count || ""}</b></button>`);
  }
  return out.join("");
}

// The drawer on a narrow screen: root gets .drawer while it is open. side: the sidebar; list: where a drag opens it
export function drawer(root, side, list) {
  const open = on => {
    root.classList.toggle("drawer", on);
    side.style.transform = "";
  };
  let t = null;   // { x, y, at, on, opening, last: [x, at] } while a press is followed
  const width = () => side.getBoundingClientRect().width;
  const follow = (from, el) => {
    el.addEventListener("touchstart", e => {
      t = null;
      if (e.touches.length !== 1 || !root.classList.contains("narrow")) return;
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
