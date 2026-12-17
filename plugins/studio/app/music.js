.pragma library

// Music theory for the window: note names, scales and the rows the roll shows. The engine knows nothing of scales:
// they only decide which rows the pencil can draw on.

var NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"]

// Semitones from the root. "chromatic" is no scale: every key is a row.
var SCALES = [
    { id: "chromatic", name: "All notes", steps: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11] },
    { id: "major", name: "Major", steps: [0, 2, 4, 5, 7, 9, 11] },
    { id: "minor", name: "Minor", steps: [0, 2, 3, 5, 7, 8, 10] },
    { id: "dorian", name: "Dorian", steps: [0, 2, 3, 5, 7, 9, 10] },
    { id: "pentatonic", name: "Pentatonic", steps: [0, 2, 4, 7, 9] },
    { id: "minorpent", name: "Minor pentatonic", steps: [0, 3, 5, 7, 10] },
    { id: "blues", name: "Blues", steps: [0, 3, 5, 6, 7, 10] }
]

var LOWEST = 24     // C1
var HIGHEST = 96    // C7

function noteName(key) {
    return NAMES[key % 12] + (Math.floor(key / 12) - 1)
}

function isBlack(key) {
    return [1, 3, 6, 8, 10].indexOf(key % 12) >= 0
}

function scaleOf(id) {
    for (var i = 0; i < SCALES.length; i++) if (SCALES[i].id === id) return SCALES[i]
    return SCALES[0]
}

function inScale(key, root, mode) {
    var steps = scaleOf(mode).steps
    return steps.indexOf(((key - root) % 12 + 12) % 12) >= 0
}

// The rows of a melodic track, highest first: every key in the scale, and any key that already has a note (drawn
// before the scale was picked), so no note is ever hidden
function melodicRows(root, mode, notes) {
    var used = {}
    for (var i = 0; i < notes.length; i++) used[notes[i].key] = true
    var rows = []
    for (var k = HIGHEST; k >= LOWEST; k--) {
        var ins = inScale(k, root, mode)
        if (ins || used[k]) rows.push({ key: k, name: noteName(k), black: isBlack(k), inScale: ins, root: (k - root) % 12 === 0 })
    }
    return rows
}

// The triad an ⌥ click draws on key (#5325): key, its third and its fifth, each taken from the scale (steps: semitones
// from root), so in C major D gives D F A. The third is the scale's of a major or minor third above (major first, so
// a chromatic "scale" gives a major triad), else a sus4 or sus2 (a pentatonic's degree with no third); the fifth the
// perfect one, else the diminished or augmented one (B in C major: B D F). On a key out of the scale (a row kept for a
// note drawn before the scale was picked), or with none of them in it, the major triad's. Keys above hi (the roll's
// top) are left out.
function chord(key, root, steps, hi) {
    var own = steps.indexOf(((key - root) % 12 + 12) % 12) >= 0
    function pick(choices) {
        for (var i = 0; own && i < choices.length; i++) {
            if (steps.indexOf(((key + choices[i] - root) % 12 + 12) % 12) >= 0) return key + choices[i]
        }
        return key + choices[0]
    }
    var keys = [key, pick([4, 3, 5, 2]), pick([7, 6, 8])]
    var out = []
    for (var i = 0; i < keys.length; i++) if (keys[i] <= hi) out.push(keys[i])
    return out
}

function drumRows(list) {
    var rows = []
    for (var i = 0; i < list.length; i++)
        rows.push({ key: list[i].key, name: list[i].name, black: false, inScale: true, root: false })
    return rows
}

// The grid sizes the pencil snaps to, in beats
var GRIDS = [
    { beats: 1, name: "1/4" },
    { beats: 0.5, name: "1/8" },
    { beats: 0.25, name: "1/16" },
    { beats: 0.125, name: "1/32" },
    { beats: 1 / 3, name: "1/4 T" },
    { beats: 1 / 6, name: "1/8 T" }
]
