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

// The last grid line a note may start on: one before the song's end, so a note pulled to the nearest never lands on it
function lastLine(grid, beats) { return Math.max(0, Math.ceil(beats / grid - EPS) - 1) * grid }

// Starts moved `amount` of the way (0.5: half, 1: onto it) to the nearest grid line. Lengths are kept, so a note's end
// moves with its start: a recorded note's length is how it was played, and a drawn one is on the grid already.
// null when no note would move (all on the grid already).
function quantize(notes, idx, grid, amount, beats) {
    var out = notes.slice(), moved = false, top = lastLine(grid, beats)
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]]
        if (!n) continue
        var line = Math.min(top, Math.max(0, Math.round(n.t / grid) * grid))
        var d = line - n.t
        if (Math.abs(d) < EPS) continue
        var m = copyNote(n)
        // Rounded to a micro-beat, so two halves of the same distance meet the line exactly
        m.t = amount >= 1 ? line : Math.round((n.t + d * amount) * 1e6) / 1e6
        out[idx[j]] = m
        moved = true
    }
    return moved ? out : null
}

// A random number from -1 to 1, more often near 0 than at the ends (two dice): most notes a little off, few by the most
function wobble(rand) { return rand() + rand() - 1 }

// Each note's start moved by up to ms milliseconds either way (spb: seconds a beat) and its velocity by up to vel, both
// at random, kept within the song (0 to beats) and 1–127. rand: a function giving 0–1 (Math.random; a fixed one in tests).
function humanize(notes, idx, ms, vel, spb, beats, rand) {
    rand = rand || Math.random
    var out = notes.slice(), dt = ms / 1000 / spb
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]]
        if (!n) continue
        var m = copyNote(n)
        m.t = Math.round(Math.max(0, Math.min(beats - EPS, n.t + wobble(rand) * dt)) * 1e6) / 1e6
        m.vel = Math.max(1, Math.min(127, Math.round(m.vel + wobble(rand) * vel)))
        out[idx[j]] = m
    }
    return out
}
