.pragma library

// The roll's selected notes (#5278): what a selection box takes, and what moving, deleting, copying, pasting and
// duplicating them does to a track's notes. Pure functions on the notes' array (the song's format, { t, len, key, vel })
// and a selection, which is a sorted array of indices into it: the roll (PianoRoll.qml) holds both and commits the
// result as one undo step. Kept apart from QML so select_test.py can run it in node.

var EPS = 1e-6

// A note's copy keeps whose it is (`r`, a linked copy's region: regions.js), so a note moved stays in its copy
function copyNote(n) {
    var m = { t: n.t, len: n.len, key: n.key, vel: n.vel === undefined ? 100 : n.vel }
    if (n.r !== undefined) m.r = n.r
    if (n.fx) m.fx = n.fx             // its own effect's group (#5367): a copy shares it
    return m
}

function sorted(sel) { return sel.slice().sort(function (a, b) { return a - b }) }

// The notes a box touches: from beat t0 to t1, on the rows whose keys are in keys (an array). A note touches it when
// any part of it is inside, as in a DAW's marquee.
function inBox(notes, t0, t1, keys) {
    var lo = Math.min(t0, t1), hi = Math.max(t0, t1), out = []
    for (var i = 0; i < notes.length; i++) {
        var n = notes[i]
        if (keys.indexOf(n.key) >= 0 && n.t < hi && n.t + n.len > lo) out.push(i)
    }
    return out
}

// A Ctrl click (or a middle click) on note i: in the selection, or out of it
function toggle(sel, i) {
    var at = sel.indexOf(i)
    var out = sel.slice()
    if (at >= 0) out.splice(at, 1)
    else out.push(i)
    return sorted(out)
}

// The indices in either, once each (a Select ⇧ box added to the selection, RollPen)
function union(a, b) {
    var out = a.slice()
    for (var i = 0; i < b.length; i++) if (out.indexOf(b[i]) < 0) out.push(b[i])
    return sorted(out)
}

function all(notes) {
    var out = []
    for (var i = 0; i < notes.length; i++) out.push(i)
    return out
}

// The key a scale step (dir 1 up, -1 down) from key: the next key in the scale, so a note out of it lands on one.
// steps: the scale's semitones from root (music.js SCALES); lo..hi the roll's range. -1 when there is none.
function stepKey(key, dir, root, steps, lo, hi) {
    for (var k = key + dir; k >= lo && k <= hi; k += dir) {
        if (steps.indexOf(((k - root) % 12 + 12) % 12) >= 0) return k
    }
    return -1
}

// The selected notes moved: dt beats later (or earlier), and each key through keyOf(key) (null: no such key). The
// whole move or nothing: a note it would take before the start, past the song's end or off the roll leaves every
// note where it is (null), so a chord keeps its shape at an edge.
function shift(notes, sel, dt, keyOf, beats) {
    var out = notes.slice()
    for (var j = 0; j < sel.length; j++) {
        var n = notes[sel[j]]
        if (!n) continue
        var t = n.t + dt, key = keyOf ? keyOf(n.key) : n.key
        if (t < -EPS || t > beats - EPS || key === null || key < 0) return null
        var m = copyNote(n)
        m.t = Math.max(0, t)
        m.key = key
        out[sel[j]] = m
    }
    return out
}

// The notes without the selected ones
function remove(notes, sel) {
    var out = []
    for (var i = 0; i < notes.length; i++) if (sel.indexOf(i) < 0) out.push(notes[i])
    return out
}

// The selected notes as the clipboard holds them: from 0, the first one's start
function copy(notes, sel) {
    var first = Infinity, out = []
    for (var j = 0; j < sel.length; j++) if (notes[sel[j]]) first = Math.min(first, notes[sel[j]].t)
    for (j = 0; j < sel.length; j++) {
        var n = notes[sel[j]]
        if (!n) continue
        var m = copyNote(n)
        m.t = n.t - first
        delete m.r                  // the clipboard's are nobody's: pasted, they are new notes
        out.push(m)
    }
    return out
}

// The clipboard's notes put in at beat at (each shortened to the song's end, one past it left out); a note already
// there, the same key at the same beat, is replaced rather than doubled. keys, when given: the only keys the track has
// rows for (a drum kit's), so a melody copied onto drums leaves out what would be saved but never drawn. sel: the
// pasted ones.
function paste(notes, clip, at, beats, keys) {
    var add = []
    for (var j = 0; j < clip.length; j++) {
        if (keys && keys.indexOf(clip[j].key) < 0) continue
        var m = copyNote(clip[j])
        m.t = at + clip[j].t
        if (m.t > beats - EPS) continue
        m.len = Math.min(m.len, beats - m.t)
        add.push(m)
    }
    var keep = []
    for (var i = 0; i < notes.length; i++) {
        var n = notes[i], same = false
        for (var k = 0; k < add.length; k++) if (add[k].key === n.key && Math.abs(add[k].t - n.t) < EPS) same = true
        if (!same) keep.push(n)
    }
    var sel = []
    for (k = 0; k < add.length; k++) sel.push(keep.length + k)
    return { notes: keep.concat(add), sel: sel }
}

// Where the marker goes after ⌘V or ⌘⌥V (#5421): the end of the pasted notes `sel`, on to the next bar's start when it
// isn't one, so ⌘V ⌘V ⌘V lays copies of a phrase one after another. Never past the song's end (`beats`); `at` when
// nothing was pasted.
function afterPaste(notes, sel, at, beatsPerBar, beats) {
    var end = -Infinity
    for (var j = 0; j < sel.length; j++) {
        var n = notes[sel[j]]
        if (n) end = Math.max(end, n.t + n.len)
    }
    if (end === -Infinity) return at
    var bar = beatsPerBar > 0 ? beatsPerBar : 4
    return Math.min(beats, Math.ceil(end / bar - EPS) * bar)
}

// The selected notes again right after themselves: as far on as they reach from the first one's start, rounded up to
// the grid, so a bar's phrase lands on the next bar. sel: the copies.
function duplicate(notes, sel, grid, beats) {
    if (!sel.length) return { notes: notes, sel: sel }
    var first = Infinity, end = -Infinity
    for (var j = 0; j < sel.length; j++) {
        var n = notes[sel[j]]
        if (!n) continue
        first = Math.min(first, n.t)
        end = Math.max(end, n.t + n.len)
    }
    var span = Math.ceil((end - first) / grid - EPS) * grid
    return paste(notes, copy(notes, sel), first + span, beats)
}

// A ⇧ drag's repeated note (#5326): one note on key at every grid step from the step under beat t0 (where the drag
// began) to the one under t1 (where it is), either way, each one step long (cut at the song's end) at velocity 100. A
// step where key already sounds (a note starting there or held over it) is skipped. The drag calls it on the notes as
// they were when it began, so dragging back takes off what it passed. sel: the new notes.
function repeat(notes, key, t0, t1, grid, beats) {
    var s0 = Math.floor(Math.max(0, Math.min(t0, t1)) / grid + EPS)
    var s1 = Math.floor(Math.max(0, Math.max(t0, t1)) / grid + EPS)
    var add = []
    for (var s = s0; s <= s1; s++) {
        var c = s * grid
        if (c > beats - EPS) break
        var busy = false
        for (var i = 0; i < notes.length && !busy; i++) {
            var n = notes[i]
            busy = n.key === key && n.t < c + grid - EPS && n.t + n.len > c + EPS
        }
        if (!busy) add.push({ t: c, len: Math.min(grid, beats - c), key: key, vel: 100 })
    }
    var sel = []
    for (var k = 0; k < add.length; k++) sel.push(notes.length + k)
    return { notes: notes.concat(add), sel: sel }
}

// The wheel over a note (#5366): the notes at idx with d added to each one's velocity, kept within 1–127, the others
// as they were. Each note gets the same amount, so a chord's loud and soft notes keep their difference until one meets
// an end.
function addVel(notes, idx, d) {
    var out = notes.slice()
    for (var j = 0; j < idx.length; j++) {
        var i = idx[j]
        if (i < 0 || i >= out.length) continue
        var m = copyNote(out[i])
        m.vel = Math.max(1, Math.min(127, Math.round(m.vel + d)))
        out[i] = m
    }
    return out
}
