// Web kit: ClaudeToEnd (config/companion/kit/README.md)
// The round ↓ over a conversation's end, as chat apps have it and as the desktop's threads do (kit/ClaudeToEnd.qml,
// #4948; here #4952): shown while you read back from the newest line, a tap glides there and the view follows what comes
// again; it fades away once there. Lines that come meanwhile don't pull the view down: this is the way back.
// It also keeps the following itself (#4992), for a session's view (detail.js), a task's conversation (taskthread.js) and
// Ask Claude's (ask.js):
// a log at its end stays there through every change that isn't a scroll (lines drawn anew, a picture or chip that
// loads after them, steps folded together, a card that grows, a keyboard or field that makes the log shorter), and
// lets go only when it is scrolled up. Asked only when a view drew, a log that grew more than AT_END_PX meanwhile
// read as left behind, and the ↓ came over your own words just sent.
// A message of Claude's too tall for the log is read from its start (#5889, answerstart.js): the log stops with its
// first line at the top and holds it there as the rest comes, until you scroll, tap the ↓ or send something.
import { answerStart } from "./answerstart.js";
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
  // following: at the end, and kept there. Set by the scrolls alone, up or at the end: a log that grows or gets
  // shorter scrolls nothing, or only to its new end
  let following = true, lastTop = 0;
  // held: the message whose start is kept at the top in place of the log's end, while following
  const starts = answerStart(log);
  let held = null;
  const atEnd = () => log.scrollHeight - log.scrollTop - log.clientHeight < AT_END_PX;
  const show = () => {
    queued = 0;
    const on = !glide && log.scrollHeight > log.clientHeight + 1 && !atEnd();
    b.classList.toggle("on", on);
    b.tabIndex = on ? 0 : -1;
  };
  // once per frame however many scrolls and redraws come in it
  const check = () => { queued ||= requestAnimationFrame(show); };
  // to the end (or a long answer's start), when following; a glide on its way goes there itself
  const pin = () => {
    if (!log.clientHeight) return;       // out of sight: seen to once it is back, which its size tells
    if (glide) return check();           // its last step comes here again, and sees what came meanwhile
    const came = starts.look();          // also when nothing follows: what came meanwhile isn't new later
    if (held && !starts.has(held)) held = null;       // folded into its turn's steps by a newer text
    if (following) {
      held ||= came;
      log.scrollTop = held ? starts.top(held) : log.scrollHeight;
      lastTop = log.scrollTop;
    }
    check();
  };

  function stop() { if (glide) { cancelAnimationFrame(glide); glide = 0; following = atEnd(); lastTop = log.scrollTop; check(); } }
  function go() {
    stop();
    held = null;
    following = true;
    const end = () => log.scrollHeight - log.clientHeight;
    const far = log.clientHeight * GLIDE_VIEWS;
    if (end() - log.scrollTop > far) log.scrollTop = end() - far;
    const from = log.scrollTop, t0 = performance.now();
    const step = now => {
      const k = Math.min(1, (now - t0) / GLIDE_MS), ease = 1 - (1 - k) ** 3;     // OutCubic, as the desktop's
      // to the end as it is now: a line that comes during the glide is part of where it goes
      log.scrollTop = from + (end() - from) * ease;
      lastTop = log.scrollTop;
      if (k < 1) glide = requestAnimationFrame(step);
      else { glide = 0; pin(); }
    };
    glide = requestAnimationFrame(step);
    show();
  }

  b.addEventListener("click", go);
  log.addEventListener("scroll", () => {
    // Up lets go, the end follows again. A scroll that comes late for a pin the log has since outgrown is neither:
    // it didn't move up, so following stays as it was
    const top = log.scrollTop;
    if (held) {
      // its own place, or as far down as a log made taller lets it: no scroll of the user's
      if (!held.el.isConnected || Math.abs(top - starts.top(held)) < 2) return check();
      // a nudge while it is only just too tall, its end still near: not a wish to follow the end, unless it is there
      if (atEnd() && log.scrollHeight - top - log.clientHeight > 2) return check();
      held = null;
      following = atEnd();
    } else if (atEnd()) following = true;
    else if (top < lastTop - 1 && !glide) following = false;
    lastTop = top;
    check();
  }, { passive: true });
  // the user's own scroll wins over the glide
  for (const ev of ["wheel", "touchstart", "pointerdown"]) log.addEventListener(ev, stop, { passive: true });
  // Lines drawn anew and each line's size (a picture that loads, a card that grows, steps folded): the lines are
  // watched one by one, as the log's own size doesn't change when what is inside it does
  const sizes = new ResizeObserver(pin);
  sizes.observe(log);       // a keyboard or a taller field makes the log shorter
  const watch = () => { sizes.disconnect(); sizes.observe(log); for (const c of log.children) sizes.observe(c); };
  new MutationObserver(() => { watch(); pin(); }).observe(log, { childList: true, subtree: true, characterData: true });
  watch();
  return {
    check,
    following: () => following,
    // to the end and following, whatever was scrolled: the view's first lines, your own words just sent
    follow() { stop(); held = null; following = true; starts.forget(); pin(); },
    // the view moved it itself (a fold opened in place): following if that left it at the end
    moved() { held = null; following = atEnd(); lastTop = log.scrollTop; check(); },
    pin,
  };
}
