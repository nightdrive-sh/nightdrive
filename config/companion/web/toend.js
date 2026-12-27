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
// It alone moves the log's scroll and writes its lines (write): read back, the line in view stays where it is through
// every change, and nothing moves it under a finger (#6136, readback.js).
import { answerStart } from "./answerstart.js";
import { icon } from "./icons.js";
import { changes } from "./keeplines.js";
import { holds } from "./keepselection.js";
import { readBack } from "./readback.js";

const AT_END_PX = 40;      // as the views' own: this close to the bottom is following along
const GLIDE_MS = 260;      // ClaudeFollow.glideToNewest's
const GLIDE_VIEWS = 2;     // from at most two views away: a longer way is jumped first, as on the desktop

// Wraps log (the scrolled element, its lines drawn anew inside it) in a box that holds the ↓ over its bottom centre
export function toEnd(log) {
  const box = document.createElement("div");
  box.className = "te-box";
  log.style.overflowAnchor = "none";       // one keeps what is read in place, not the browser too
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
  let following = true;
  // held: the message whose start is kept at the top in place of the log's end, while following
  const starts = answerStart(log);
  let held = null;
  // While the log moves: the lines that wait for its rest; late: its end waits too, { from: the scroll then, held: then }
  let waits = null, late = null;
  const place = readBack(log, () => {
    if (waits !== null) return write(waits);
    if (late) pin();
    check();
  });
  const left = () => log.scrollHeight - place.room() - log.scrollTop - log.clientHeight;
  const atEnd = () => left() < AT_END_PX;
  const show = () => {
    queued = 0;
    const on = !glide && log.scrollHeight - place.room() > log.clientHeight + 1 && !atEnd();
    b.classList.toggle("on", on);
    b.tabIndex = on ? 0 : -1;
  };
  // once per frame however many scrolls and redraws come in it
  const check = () => { queued ||= requestAnimationFrame(show); };
  // to the end (or a long answer's start), when following; a glide on its way goes there itself
  const pin = () => {
    if (!log.clientHeight) return;       // out of sight: seen to once it is back, which its size tells
    if (glide) return check();           // its last step comes here again, and sees what came meanwhile
    const came = starts.look(), before = held;       // also when nothing follows: what came meanwhile isn't new later
    if (held && !starts.has(held)) held = null;       // folded into its turn's steps by a newer text
    if (following) {
      held ||= came;
      if (place.held()) {                // not under a finger: once it is let go and rests
        late ||= { from: log.scrollTop, held: before };
        return check();
      }
      late = null;
      place.noRoom();
      place.set(held ? starts.top(held) : log.scrollHeight);
    } else place.settle();
    check();
  };

  function stop() { if (glide) { cancelAnimationFrame(glide); glide = 0; following = atEnd(); place.mark(); check(); } }
  // The log moves to its end now, whatever moved it: the lines that waited are drawn
  function free() {
    stop();
    place.calm();
    held = null;
    following = true;
    late = null;
    if (waits !== null) write(waits);
  }
  function go() {
    free();
    place.noRoom();
    const end = () => log.scrollHeight - log.clientHeight;
    const far = log.clientHeight * GLIDE_VIEWS;
    if (end() - log.scrollTop > far) place.set(end() - far);
    const from = log.scrollTop, t0 = performance.now();
    const step = now => {
      const k = Math.min(1, (now - t0) / GLIDE_MS), ease = 1 - (1 - k) ** 3;     // OutCubic, as the desktop's
      // to the end as it is now: a line that comes during the glide is part of where it goes
      place.set(from + (end() - from) * ease);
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
    const top = log.scrollTop, by = place.scrolled();
    // What came under the finger isn't in sight yet: the end is where it was then, unless one goes up from that, or
    // reads on in a long answer that came
    if (late && !late.held) {
      if (top > late.from - AT_END_PX && !(held && top > starts.top(held) + 2)) return check();
      held = late = null;
      following = atEnd();
      return check();
    }
    if (held) {
      // its own place, or as far down as a log made taller lets it: no scroll of the user's
      if (!held.el.isConnected || Math.abs(top - starts.top(held)) < 2) return check();
      // a nudge while it is only just too tall, its end still near: not a wish to follow the end, unless it is there
      if (atEnd() && left() > 2) return check();
      held = null;
      following = atEnd();
    } else if (!by) return check();      // written here: no wish of the user's
    // up from where room held the place, the end is near but not what is read
    else if (atEnd() && (!place.room() || by > 0)) following = true;
    else if (by < 0 && !glide) following = false;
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
  // The log's lines as html; still: the scroll stays, whatever changes over what is read (a fold opened in place, a tap
  // of the user's). Read back, or under a finger, what would move the line in view waits; words selected in it too
  function write(html, { still = false } = {}) {
    if (holds(log, () => write(html, { still }))) { waits = null; return; }        // an older one that waited is out of date
    const lines = changes(log, html), moving = place.held() || (!following && place.moves());
    if (moving && !still && log.clientHeight && lines.at <= place.first()) { waits = html; return; }
    waits = null;
    if (still) {
      place.keep(lines.apply, lines.now, true);
      moved();
    } else if (following && !place.held()) {
      lines.apply();
      pin();
    } else if (!place.keep(lines.apply, lines.now)) following = atEnd();      // another conversation, or a new one
  }

  function moved() { place.calm(); held = null; following = atEnd(); check(); }

  return {
    check,
    write,
    following: () => following,
    // Something is read in it that isn't its end, or a finger is on it: what shows stays as it is (keptlines.js)
    reading: () => !following || place.held(),
    // to the end and following, whatever was scrolled: the view's first lines, your own words just sent
    follow() { free(); starts.forget(); pin(); },
    // the view moved it itself (back where it was read): following if that left it at the end
    moved,
    pin,
  };
}
