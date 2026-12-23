// A drawer from the bottom (Ask Claude's, ask.js, #5789) coming, going and pulled down with the finger, as an iPhone
// app's sheet: it follows a pull that starts on its head, or on its conversation when that is at its top already, and
// goes when let go past a third of its height or flicked (askplace.js goes); short of that it slides back. What is
// under it stays where it is, dimmed by the shade, which clears as the drawer goes. Nothing moves by itself with Reduce
// motion.
import { goes } from "./askplace.js";
import { EASE, MS, moves, painted } from "./viewslide.js";

const DECIDE_PX = 8;      // moved this far, it is a pull (down) or not (up, sideways)
const HOLD_MS = 400;      // still before this long: a hold (selecting text), not a pull
const SLIDE_MS = 220;
const OPTS = { duration: MS, easing: EASE };
const away = [{ transform: "translateY(100%)" }, { transform: "none" }];
const dim = [{ opacity: 0 }, { opacity: 1 }];
const settle = els => { for (const el of els) for (const a of el.getAnimations()) a.cancel(); };

export function rise(sheet, shade) {
  settle([sheet, shade]);
  sheet.style.transform = sheet.style.transition = shade.style.opacity = shade.style.transition = "";
  if (moves()) painted([sheet.animate(away, OPTS), shade.animate(dim, OPTS)]);
}

// then() once it is out of sight: at once when the finger took it there (its transform still set), when nothing moves,
// or with now. Not called when it rose again meanwhile (its animation cancelled)
export function sink(sheet, shade, then, { now = false } = {}) {
  settle([sheet, shade]);
  if (now || !moves() || sheet.style.transform) return then();
  const o = { ...OPTS, fill: "forwards" };
  const anims = [sheet.animate([...away].reverse(), o), shade.animate([...dim].reverse(), o)];
  anims[0].finished.then(() => { then(); settle([sheet, shade]); }, () => {});
}

// heads: where a pull always counts; log: the scroller, where it does from its top. close(): it has been pulled away
export function pullDown(sheet, shade, { heads, log, close }) {
  let t = null;       // { x, y, at, on, pts: [[y, at]] } while a press is followed
  const put = (y, move = "") => {
    sheet.style.transition = move && `transform ${move}`;
    shade.style.transition = move && `opacity ${move}`;
    sheet.style.transform = y ? `translateY(${y}px)` : "";
    shade.style.opacity = y ? String(1 - Math.min(1, y / sheet.offsetHeight)) : "";
  };
  sheet.addEventListener("touchstart", e => {
    if (t?.on) return;           // a second finger doesn't take the pull over
    t = null;
    if (e.touches.length !== 1 || sheet.style.transition || sheet.getAnimations().length) return;
    if (!heads.some(h => h.contains(e.target)) && !(log.contains(e.target) && log.scrollTop <= 0)) return;
    t = { x: e.touches[0].clientX, y: e.touches[0].clientY, at: e.timeStamp, on: false, pts: [] };
  }, { passive: true });
  sheet.addEventListener("touchmove", e => {
    if (!t) return;
    const p = e.touches[0], dy = p.clientY - t.y;
    if (!t.on) {
      if (Math.hypot(p.clientX - t.x, dy) < DECIDE_PX) return;
      if (dy <= Math.abs(p.clientX - t.x) || e.timeStamp - t.at > HOLD_MS || String(getSelection())) { t = null; return; }
      t.on = true;
    }
    e.preventDefault();          // not the conversation's own scroll under it
    t.pts.push([p.clientY, e.timeStamp]);
    if (t.pts.length > 5) t.pts.shift();
    put(Math.max(0, dy));
  }, { passive: false });
  const end = e => {
    if (!t?.on) { t = null; return; }
    const s = t, [y0, t0] = s.pts[0], [y1] = s.pts.at(-1);
    t = null;
    // its speed to the let go, not to its last move: held still before it, it is no flick
    const gone = e.type === "touchend" && goes(y1 - s.y, (y1 - y0) / Math.max(1, e.timeStamp - t0), sheet.offsetHeight);
    const ms = moves() ? SLIDE_MS : 0;
    put(gone ? sheet.offsetHeight : 0, `${ms}ms cubic-bezier(.2, .7, .3, 1)`);
    setTimeout(() => {
      sheet.style.transition = shade.style.transition = "";
      if (gone) close();
    }, ms);
  };
  sheet.addEventListener("touchend", end);
  sheet.addEventListener("touchcancel", end);
}
