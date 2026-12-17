.pragma library

// The playhead drawn between the engine's `pos` events (#5324). They come ~30 times a second, so on a 120 Hz screen a
// playhead drawn only where they say moves in visible steps; drawn every frame it glides. Each frame it is put where the
// song is now: the last pos's beat plus the song's pace since it came, the pace measured from the pos events of the
// last two seconds (the tempo, as the window sees it, needs no message of its own). Their arrival wobbles by a few ms,
// so the drawn beat isn't set to each new estimate but pulled towards it, and never moves back: only a jump (the loop
// coming round, a locate, Play from elsewhere) is drawn as one. Times are in seconds.

var WINDOW = 2.0       // the pace is measured over this much of the last pos events
var MIN_SPAN = 0.15    // and only once they span this much; before that the last pace measured stands
var AHEAD = 0.1        // at most this far past the last pos (it may be late, or playing may have stopped)
var PULL = 0.08        // the drawn beat closes on where the song is with this time constant
var JUMP = 0.25        // a pos this many beats from where the song was expected to be is a jump, drawn at once
var BACK = 0.02        // and one this far behind it (← to the grid step before, however near): never drawn back
var LATE = 0.03        // otherwise; within this much of the song's time behind, a pos only came late, which it may

function make() {
    return { playing: false, beat: 0, at: 0, rate: 0, seen: [], shown: 0, drawnAt: 0 }
}

// Where the song is expected to be at `now`, from the last pos and the pace
function expected(s, now) {
    return s.beat + s.rate * Math.max(0, Math.min(AHEAD, now - s.at))
}

// A pos came (or the marker moved, stopped): beat at now
function heard(s, beat, playing, now) {
    const off = beat - expected(s, now)
    const jumped = !s.playing || !playing || off > Math.max(JUMP, s.rate * 0.25) || off < -Math.max(BACK, s.rate * LATE)
    if (jumped) {
        // The pace is kept across a jump: the loop coming round plays on at the same tempo
        s.seen = []
        s.shown = beat
        s.drawnAt = now
    }
    s.seen.push([now, beat])
    while (s.seen.length > 2 && now - s.seen[0][0] > WINDOW) s.seen.shift()
    const first = s.seen[0]
    if (now - first[0] >= MIN_SPAN) s.rate = Math.max(0, (beat - first[1]) / (now - first[0]))
    s.playing = playing
    s.beat = beat
    s.at = now
    return s
}

// The beat to draw for a frame at now
function frame(s, now) {
    if (!s.playing) return s.beat
    const dt = Math.max(0, now - s.drawnAt)
    const target = expected(s, now)
    let next = s.shown + s.rate * dt
    next += (target - next) * Math.min(1, dt / PULL)
    s.shown = Math.max(s.shown, Math.min(next, target + s.rate * AHEAD))
    s.drawnAt = now
    return s.shown
}
