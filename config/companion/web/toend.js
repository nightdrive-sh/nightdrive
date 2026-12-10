// The round ↓ over a conversation's end, as chat apps have it and as the desktop's threads do (kit/ClaudeToEnd.qml,
// #4948; here #4952): shown while you read back from the newest line, a tap glides there and the view follows what comes
// again (the views follow whenever their log is at its end); it fades away once there. Lines that come meanwhile don't
// pull the view down: this is the way back. For a session's view (detail.js) and a task's conversation (taskthread.js).
import { icon } from "./icons.js";

const AT_END_PX = 40;      // as the views' own: this close to the bottom is following along
const GLIDE_MS = 260;      // ClaudeFollow.glideToNewest's
const GLIDE_VIEWS = 2;     // from at most two views away: a longer way is jumped first, as on the desktop

// Wraps log (the scrolled element, its lines drawn anew inside it) in a box that holds the ↓ over its bottom centre
export function toEnd(log) {
  const box = document.createElement("div");
  box.className = "te-box";
  log.before(box);
  box.append(log);
  const b = document.createElement("button");
  b.className = "te-go";
  b.type = "button";
  b.setAttribute("aria-label", "To the newest");
  b.innerHTML = icon("arrow-down", 18);
  box.append(b);

  let glide = 0, queued = 0;
  const atEnd = () => log.scrollHeight - log.scrollTop - log.clientHeight < AT_END_PX;
  const show = () => {
    queued = 0;
    const on = !glide && log.scrollHeight > log.clientHeight + 1 && !atEnd();
    b.classList.toggle("on", on);
    b.tabIndex = on ? 0 : -1;
  };
  // once per frame however many scrolls and redraws come in it
  const check = () => { queued ||= requestAnimationFrame(show); };

  function stop() { if (glide) { cancelAnimationFrame(glide); glide = 0; check(); } }
  function go() {
    stop();
    const end = () => log.scrollHeight - log.clientHeight;
    const far = log.clientHeight * GLIDE_VIEWS;
    if (end() - log.scrollTop > far) log.scrollTop = end() - far;
    const from = log.scrollTop, t0 = performance.now();
    const step = now => {
      const k = Math.min(1, (now - t0) / GLIDE_MS), ease = 1 - (1 - k) ** 3;     // OutCubic, as the desktop's
      // to the end as it is now: a line that comes during the glide is part of where it goes
      log.scrollTop = from + (end() - from) * ease;
      if (k < 1) glide = requestAnimationFrame(step);
      else { glide = 0; log.scrollTop = end(); check(); }
    };
    glide = requestAnimationFrame(step);
    show();
  }

  b.addEventListener("click", go);
  log.addEventListener("scroll", check, { passive: true });
  // the user's own scroll wins over the glide
  for (const ev of ["wheel", "touchstart", "pointerdown"]) log.addEventListener(ev, stop, { passive: true });
  // lines drawn anew, steps opened, a keyboard that makes the log shorter: none of them is a scroll
  new MutationObserver(check).observe(log, { childList: true, subtree: true });
  new ResizeObserver(check).observe(log);
  return { check };
}
