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
  let finger = false, hand = false, timer = 0;       // hand: what moves it began with a finger or a wheel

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
  // How far the first of them still there has moved
  function moved() {
    const m = marks.find(([el]) => el.parentElement === log);
    return m ? m[0].getBoundingClientRect().top - edge() - m[1] : 0;
  }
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
  const soon = () => { clearTimeout(timer); timer = setTimeout(rest, REST_MS); };
  // Moved since it was last known: its scroll event is still to come, or never does (it was out of sight)
  const moves = () => {
    if (!finger && !timer && log.clientHeight && Math.abs(log.scrollTop - last) >= 1) soon();
    return finger || timer > 0;
  };

  log.addEventListener("wheel", () => { hand = true; soon(); }, { passive: true });
  log.addEventListener("touchstart", e => {
    finger = hand = true;
    clearTimeout(timer);
    timer = 0;
    // Heard where it began: a line drawn anew under the finger is out of the log, and its end would never come here.
    // One the app goes to the background under may have none
    const up = u => {
      if (u.touches?.length) return;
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
      clearTimeout(timer);
      timer = 0;
      finger = hand = false;
      last = log.scrollTop;
      mark();
    },
    noRoom: () => setRoom(0),
    // change() run with what is read staying where it is; still: with the scroll staying instead
    keep(change, still = false) {
      if (!log.clientHeight) return change();
      const moving = moves(), top = log.scrollTop, height = log.clientHeight;
      if (!moving && !still && !marks.length) mark();
      // More room than any scroll takes while it changes: nothing takes it up, not even words WebKit lays out as no
      // height at first (keepplace.js, #5890)
      setRoom(Math.ceil(top + height));
      change();
      const real = log.scrollHeight - room, to = Math.max(0, moving || still ? top : top + moved());
      setRoom(still ? 0 : Math.max(0, Math.ceil(to + height - real)));
      if (!moving && Math.abs(log.scrollTop - to) >= .5) log.scrollTop = to;
      if (moving) return;
      last = log.scrollTop;
      if (still) mark(); else remark();
    },
    // Something got another size by itself (a picture loaded over it): as keep()
    settle() {
      if (moves() || !log.clientHeight) return;
      const by = moved();
      if (Math.abs(by) < 1) return;
      log.scrollTop += by;
      last = log.scrollTop;
      remark();
    },
  };

  // The marks after a change: the first that stayed keeps the place it had, or what a pixel can't say would add up
  function remark() {
    const was = marks.find(([el]) => el.parentElement === log);
    mark();
    const now = was && marks.find(([el]) => el === was[0]);
    if (now && Math.abs(now[1] - was[1]) < 1) for (const m of marks) m[1] += was[1] - now[1];
  }
}
