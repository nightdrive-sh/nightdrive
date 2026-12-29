.pragma library
// A two-finger sideways swipe's rule (#5652), for Reader's PageSwipe.qml (a page turned) and AppSwipeNav.qml (back and
// forward, #6210): pure functions over plain numbers, so Reader's swipe_test.py and swipenav_test.py can check them. Distances are content pixels (the touchpad's pixelDelta × Scroll.js's touchScale, as the lists scroll).
//
// - The first few pixels decide what the gesture is: sideways enough and it is a page swipe, else a scroll, which
//   leaves the page alone until the fingers lift (a vertical scroll's sideways drift never turns it).
// - A page swipe moves the page with the fingers, so it is clear the turn is coming; at the last page it gives a
//   little and stops.
// - When the fingers lift it turns if they went `distance` (one comfortable flick, as Brave's and macOS's back
//   swipe), or at least `flickMin` at `flickSpeed` or faster: a quick short flick counts, a slow short one doesn't.

var TUNING = {
    lockAt: 10,          // px moved before the gesture's direction is decided
    ratio: 1.5,          // sideways at least this many times its up-and-down: a page swipe
    distance: 64,        // px: a swipe this long turns at any speed
    flickMin: 16,        // px: a flick shorter than this never turns
    flickSpeed: 500,     // px/s at the lift: a flick this quick turns from flickMin on
    speedWindow: 100,    // ms of events the lift's speed is read from
    liftGap: 60,         // ms: fingers that stopped this long before lifting have no speed
    followMax: 0.4,      // the page follows the fingers up to this share of its width (short of where the list's
                         // own position would make the next page current)
    rubber: 0.3,         // with no page that way, it moves this share of the fingers' distance
    rubberMax: 40        // and no further than this
}

function sign(v) { return v < 0 ? -1 : 1 }

// "x" (a page swipe), "y" (a scroll) or "" (not yet decided) for the distances moved so far
function lock(dx, dy, t) {
    t = t || TUNING
    if (Math.hypot(dx, dy) < t.lockAt) return ""
    return Math.abs(dx) >= t.ratio * Math.abs(dy) ? "x" : "y"
}

// The fingers' speed (px/s, signed) when they lifted at `now`, from the samples [[time ms, dx], ...]: none if they
// had stopped before. The span is at least 16 ms, so a single event isn't read as an infinitely fast one.
function speedAt(samples, now, t) {
    t = t || TUNING
    if (!samples.length || now - samples[samples.length - 1][0] > t.liftGap) return 0
    let sum = 0, first = now
    for (const s of samples) {
        if (now - s[0] > t.speedWindow) continue
        sum += s[1]
        first = Math.min(first, s[0])
    }
    return sum / Math.max(now - first, 16) * 1000
}

// The turn when the fingers lift after `dx` at speed `v`: 1 the next page (fingers to the left, content moving left),
// -1 the one before, 0 none
function decide(dx, v, t) {
    t = t || TUNING
    const a = Math.abs(dx)
    const fires = a >= t.distance || (a >= t.flickMin && Math.abs(v) >= t.flickSpeed && sign(v) === sign(dx))
    return fires ? (dx < 0 ? 1 : -1) : 0
}

// How far the page moves (+ = towards the next) for the fingers' `off` (the same sign), in a list `width` wide;
// canBack and canOn: there is a page that way
function follow(off, width, canBack, canOn, t) {
    t = t || TUNING
    if (off === 0) return 0
    if (off > 0 ? canOn : canBack) return sign(off) * Math.min(Math.abs(off), width * t.followMax)
    return sign(off) * Math.min(Math.abs(off) * t.rubber, t.rubberMax)
}
