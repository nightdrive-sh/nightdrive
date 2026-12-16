.pragma library

// The FM synth's starting points, as presets.js is the synth's: each only a setting of the same few controls
// (project.rs › FmParams), so a preset is where a sound is found from, not another machine. LIST and DEFAULTS are
// read by the engine's tests too (engine/src/fm_test.rs renders a note of each, and holds DEFAULTS to FmParams'), so
// they stay plain JSON: quoted keys, no comments inside. Each preset lists every one of MACROS (Vary and the nearest
// preset compare them); the rest are at DEFAULTS unless given.

var MACROS = ["tone", "shape", "bell", "length", "bite", "width", "motion"]

var DEFAULTS = { "tone": 0.3, "shape": 0.12, "bell": 0, "length": 0.55, "bite": 0.55, "width": 0.35, "motion": 0.25,
                 "glide": 0, "octave": 0, "mono": false }

var LIST = [
    { "name": "E-piano", "fm": { "tone": 0.3, "shape": 0.12, "bell": 0, "length": 0.55, "bite": 0.55, "width": 0.35, "motion": 0.25 } },
    { "name": "Bell", "fm": { "tone": 0.45, "shape": 0.04, "bell": 0.9, "length": 0.8, "bite": 0.3, "width": 0.35, "motion": 0 } },
    { "name": "Bass", "fm": { "tone": 0.62, "shape": 0.15, "bell": 0, "length": 0.3, "bite": 0.6, "width": 0, "motion": 0, "glide": 0.15, "octave": -1, "mono": true } },
    { "name": "Brass", "fm": { "tone": 0.6, "shape": 0.62, "bell": 0, "length": 0.45, "bite": 0.2, "width": 0.4, "motion": 0.1 } },
    { "name": "Pluck", "fm": { "tone": 0.45, "shape": 0, "bell": 0, "length": 0.3, "bite": 0.7, "width": 0.3, "motion": 0 } },
    { "name": "Organ", "fm": { "tone": 0.3, "shape": 0.5, "bell": 0, "length": 0.3, "bite": 0.25, "width": 0.3, "motion": 0.35 } },
    { "name": "Mallet", "fm": { "tone": 0.35, "shape": 0, "bell": 0.5, "length": 0.35, "bite": 0.4, "width": 0.2, "motion": 0 } },
    { "name": "Glass pad", "fm": { "tone": 0.35, "shape": 0.85, "bell": 0.3, "length": 0.65, "bite": 0.1, "width": 0.8, "motion": 0.2 } }
]

// A preset's whole setting: its controls over the defaults
function full(fm) {
    var s = {}
    for (var k in DEFAULTS) s[k] = DEFAULTS[k]
    for (var j in fm) s[j] = fm[j]
    return s
}
