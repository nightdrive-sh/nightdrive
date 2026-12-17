.pragma library

// Quantize and Humanize (#5371): the notes at idx (indices into a track's notes, the song's format { t, len, key, vel })
// pulled toward the grid, or given small random errors. Pure functions returning a new array, the other notes as they
// were and every note at its index, so a selection stays on its notes: the roll (PianoRoll.qml) commits the result as
// one undo step. Kept apart from QML so groove_test.py can run it in node.

var EPS = 1e-6

// How much a press of Humanize does: a start up to this many milliseconds early or late (in beats by the tempo, so it
// sounds the same at any tempo), a velocity up to this much softer or louder. Small enough to sound played, not wrong.
var HUMAN_MS = 12
var HUMAN_VEL = 8

// A note's copy, every field kept (a linked copy's `r`, an effect's `fx`)
function copyNote(n) {
    var m = {}
    for (var k in n) m[k] = n[k]
    if (m.vel === undefined) m.vel = 100
    return m
}

// A linked copy's note (#5323, regions.js): its region's span ({ id, pattern, start, len }, Regions.spans), or null for
// a note of the track's own
function regionOf(n, spans) {
    if (!n.r || !spans) return null
    for (var i = 0; i < spans.length; i++) if (spans[i].id === n.r) return spans[i]
    return null
}
// The pattern's note a linked note plays: every copy of it has the same name, so each is changed the same way. Two
// copies changed differently would both go into the pattern, doubling the note in every copy (regions.js fold).
function patternNote(n, g) { return g.pattern + "|" + n.key + "|" + Math.round((n.t - g.start) * 1e6) }

// Where a note may start: within the song, and a linked note within its region, as one leaving it would be taken
// out of every other copy (fold). [lo, hi] in beats.
function bounds(g, beats) {
    return g ? [g.start, Math.min(beats, g.start + g.len) - EPS] : [0, beats - EPS]
}

function micro(t) { return Math.round(t * 1e6) / 1e6 }

// Starts moved `amount` of the way (0.5: half, 1: onto it) to the nearest grid line. Lengths are kept, so a note's end
// moves with its start: a recorded note's length is how it was played, and a drawn one is on the grid already. A
// linked note goes to the nearest line only when it is inside its region (else it stays), every copy of it alike. spans: the
// track's linked copies (Regions.spans; [] or left out when it has none). null when no note would move.
function quantize(notes, idx, grid, amount, beats, spans) {
    var out = notes.slice(), moved = false, offs = {}
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]]
        if (!n) continue
        var g = regionOf(n, spans), name = g ? patternNote(n, g) : ""
        var off = g ? offs[name] : undefined
        if (off === undefined) {
            var b = bounds(g, beats)
            var lo = Math.ceil(b[0] / grid - EPS) * grid, hi = Math.floor(b[1] / grid + EPS) * grid
            if (hi > b[1]) hi -= grid
            // A linked note whose nearest line is outside its region stays: the next line in would be further off
            var line = Math.round(n.t / grid) * grid
            if (line < lo - EPS || line > hi + EPS) line = g ? n.t : Math.min(hi, Math.max(lo, line))
            // Rounded to a micro-beat, so two halves of the same distance meet the line exactly
            var t = amount >= 1 ? line : micro(n.t + (line - n.t) * amount)
            off = t - (g ? g.start : 0)
            if (g) offs[name] = off
        }
        var to = (g ? g.start : 0) + off
        if (Math.abs(to - n.t) < EPS) continue
        var m = copyNote(n)
        m.t = to
        out[idx[j]] = m
        moved = true
    }
    return moved ? out : null
}

// A random number from -1 to 1, more often near 0 than at the ends (two dice): most notes a little off, few by the most
function wobble(rand) { return rand() + rand() - 1 }

// Each note's start moved by up to ms milliseconds either way (spb: seconds a beat) and its velocity by up to vel, both
// at random, kept within the song (a linked note within its region, every copy of it alike: spans as quantize's) and
// 1–127. rand: a function giving 0–1 (Math.random; a fixed one in tests).
function humanize(notes, idx, ms, vel, spb, beats, spans, rand) {
    rand = rand || Math.random
    var out = notes.slice(), dt = ms / 1000 / spb, dice = {}
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]]
        if (!n) continue
        var g = regionOf(n, spans), name = g ? patternNote(n, g) : ""
        var d = g ? dice[name] : undefined
        if (d === undefined) {
            d = [wobble(rand) * dt, wobble(rand) * vel]
            if (g) dice[name] = d
        }
        var b = bounds(g, beats), m = copyNote(n)
        m.t = micro(Math.max(b[0], Math.min(b[1], n.t + d[0])))
        m.vel = Math.max(1, Math.min(127, Math.round(m.vel + d[1])))
        out[idx[j]] = m
    }
    return out
}
