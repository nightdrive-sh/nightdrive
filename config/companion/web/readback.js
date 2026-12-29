// Where a conversation is read back, kept to the pixel while its lines change (#6136), for toend.js, the one that moves a
// conversation's scroll. On an iPhone it jumped up and down as messages came: each one wrote the whole log anew and set
// its scroll after, a scroll set while a finger or its glide moves it takes it back to where the page last knew it, and
// Safari doesn't hold what is read in place by itself (overflow-anchor) as Chromium does.
// - Lines go in and out one by one (keeplines.js): what comes under the line read moves nothing, and nothing is written.
// - What changes over it moves the scroll by as much, once: marks, the lines in view and where each is.
// - While it moves by itself (a finger, its glide, the page's own top bar tapped) no scroll is written. Lines that would
//   need one wait until it rests.
// - Lines that go under it (Working, a step) may leave less than fills the screen, and the browser would take the scroll
//   up: room, empty space at its end, holds it, and goes as soon as it isn't needed.

const REST_MS = 150;       // without a scroll, and no finger on it: at rest (a glide's scrolls come every frame)

// log: the scrolled element; rested(): it is at rest, once each time
export function readBack(log, rested) {
  let last = 0;              // the scroll as it was last known: another one is somebody's
  let marks = [];            // [line, its top from the log's], the first in view first
  let room = 0;
  let finger = false, hand = false, timer = 0, frame = 0;       // hand: what moves it began with a finger or a wheel

  const edge = () => log.getBoundingClientRect().top + log.clientTop;
  // The first line in view: they are in order, one under another
  function first() {
    const top = edge(), lines = log.children;
    let a = 0, z = lines.length;
    while (a < z) {
      const m = (a + z) >> 1;
      if (lines[m].getBoundingClientRect().bottom > top) z = m; else a = m + 1;
    }
    return a;
  }
  function mark() {
    marks = [];
    if (!log.clientHeight) return;
    const top = edge(), end = top + log.clientHeight;
    for (let i = first(); i < log.children.length; i++) {
      const at = log.children[i].getBoundingClientRect().top;
      if (at > end) break;
      marks.push([log.children[i], at - top]);
    }
  }
  const off = m => m[0].getBoundingClientRect().top - edge() - m[1];       // how far a mark's line has moved
  function setRoom(px) {
    if (px === room) return;
    log.style.paddingBottom = "";
    room = px;
    if (px) log.style.paddingBottom = `${parseFloat(getComputedStyle(log).paddingBottom) + px}px`;
  }
  function rest() {
    timer = 0;
    if (finger) return;
    hand = false;
    last = log.scrollTop;
    if (log.clientHeight) setRoom(Math.max(0, Math.min(room, Math.ceil(last + log.clientHeight - log.scrollHeight + room))));
    mark();
    rested();
  }
  // The time alone doesn't say it rests: a page busy for longer than that hears of the glide's scrolls only at its next
  // frame, after its timers, and drew what waited in the middle of the glide (#6249). So a frame without a scroll says it
  const unsoon = () => { clearTimeout(timer); cancelAnimationFrame(frame); timer = 0; };
  const soon = () => { unsoon(); timer = setTimeout(() => { frame = requestAnimationFrame(rest); }, REST_MS); };
  // Moved since it was last known: its scroll event is still to come, or never does (it was out of sight)
  const moves = () => {
    if (!finger && !timer && log.clientHeight && Math.abs(log.scrollTop - last) >= 1) soon();
    return finger || timer > 0;
  };

  log.addEventListener("wheel", () => { hand = true; soon(); }, { passive: true });
  log.addEventListener("touchstart", e => {
    finger = hand = true;
    unsoon();
    // Heard where it began: a line drawn anew under the finger is out of the log, and its end would never come here.
    // One the app goes to the background under may have none. A finger elsewhere on the screen isn't this one
    const up = u => {
      if ([...(u.touches || [])].some(x => x.target === e.target || log.contains(x.target))) return;
      for (const ev of ["touchend", "touchcancel"]) e.target.removeEventListener(ev, up);
      document.removeEventListener("visibilitychange", up);
      finger = false;
      soon();
    };
    for (const ev of ["touchend", "touchcancel"]) e.target.addEventListener(ev, up, { passive: true });
    document.addEventListener("visibilitychange", up);
  }, { passive: true });

  return {
    // A finger is on it, or what it began goes on: its end isn't pinned either
    held: () => hand && moves(),
    moves,
    first,
    room: () => room,
    // A scroll event: how far it went, 0 for one written here
    scrolled() {
      const by = log.scrollTop - last;
      if (Math.abs(by) < 1) return 0;
      last = log.scrollTop;
      if (!finger) soon();
      return by;
    },
    // Written on purpose: known here, at rest from now on
    set(top) {
      if (top !== undefined) log.scrollTop = top;
      last = log.scrollTop;
    },
    calm() {
      unsoon();
      finger = hand = false;
      last = log.scrollTop;
      mark();
    },
    mark,
    noRoom: () => setRoom(0),
    // change() run with what is read staying where it is; still: with the scroll staying instead. now(line): the line that
    // is it after (keeplines.js). false when nothing that was in view is there any more: what is there now shows
    keep(change, now, still = false) {
      if (!log.clientHeight) { change(); return true; }
      const moving = moves(), top = log.scrollTop, height = log.clientHeight;
      if (!moving && !still && !marks.length) mark();
      // More room than any scroll takes while it changes: nothing takes it up, not even words WebKit lays out as no
      // height at first (keepplace.js, #5890)
      setRoom(Math.ceil(top + height));
      change();
      const real = log.scrollHeight - room;
      let lead = null;
      if (!moving && !still) for (const [el, at] of marks) if ((lead = now(el))) { lead = [lead, at]; break; }
      const lost = !moving && !still && !lead;
      const to = Math.max(0, lead ? top + off(lead) : lost ? Math.min(top, real - height) : top);
      // (more than the log's own height would make it taller)
      setRoom(still || lost ? 0 : Math.max(0, Math.min(height - 40, Math.ceil(to + height - real))));
      if (moving) return true;
      if (Math.abs(log.scrollTop - to) >= .5) log.scrollTop = to;
      last = log.scrollTop;
      remark(lead);
      return !lost;
    },
    // Something got another size by itself (a picture loaded over it): as keep()
    settle() {
      if (moves() || !log.clientHeight) return;
      // The first itself drawn anew (a card opened by its own, addedcard.js): it grew in its place, nothing over it did
      const lead = marks[0];
      if (lead?.[0].parentElement !== log) return mark();
      const by = off(lead);
      if (Math.abs(by) < 1) return;
      log.scrollTop += by;
      last = log.scrollTop;
      remark(lead);
    },
  };

  // The marks after a change: was, the one kept in place, has the place it had, or what a pixel can't say would add up
  function remark(was) {
    mark();
    const now = was && marks.find(([el]) => el === was[0]);
    if (now && Math.abs(now[1] - was[1]) < 1) for (const m of marks) m[1] += was[1] - now[1];
  }
}
