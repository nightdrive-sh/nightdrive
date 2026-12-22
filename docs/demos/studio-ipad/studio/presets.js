// Copied from plugins/studio/app/presets.js on 23.12.2026 (a QML library a page can't load), as Presets here: not kept in step.
"use strict";
const Presets = (() => {
// The synth's starting points. Each is only a setting of the same few controls (project.rs › SynthParams), so picking
// one and turning a control from there is how a sound is found: no preset is a different machine.

var MACROS = ["wave", "bright", "shape", "length", "width", "motion", "bite"]

function p(wave, bright, shape, length, width, motion, bite, more) {
    var s = { wave: wave, bright: bright, shape: shape, length: length, width: width, motion: motion, bite: bite,
              sub: 0, resonance: 0.2, glide: 0, octave: 0, mono: false }
    for (var k in more) s[k] = more[k]
    return s
}

var LIST = [
    { name: "Keys", synth: p(0.4, 0.45, 0.25, 0.55, 0.2, 0.05, 0.2) },
    { name: "Pluck", synth: p(0.67, 0.5, 0.05, 0.35, 0.3, 0, 0.6) },
    { name: "Bass", synth: p(0.67, 0.3, 0.35, 0.35, 0.1, 0, 0.55, { sub: 0.5, mono: true, glide: 0.2, octave: -1 }) },
    { name: "Sub", synth: p(0.15, 0.25, 0.45, 0.4, 0, 0, 0.1, { sub: 0.8, mono: true, octave: -1 }) },
    { name: "Acid", synth: p(0.67, 0.2, 0.3, 0.3, 0, 0, 0.9, { resonance: 0.85, mono: true, glide: 0.35, octave: -1 }) },
    { name: "Lead", synth: p(0.85, 0.6, 0.45, 0.5, 0.4, 0.15, 0.35, { mono: true, glide: 0.25 }) },
    { name: "Brass", synth: p(0.67, 0.35, 0.55, 0.45, 0.45, 0.05, 0.7) },
    { name: "Strings", synth: p(0.67, 0.5, 0.72, 0.6, 0.9, 0.2, 0.05) },
    { name: "Pad", synth: p(0.67, 0.45, 0.9, 0.6, 0.85, 0.25, 0) },
    { name: "Glass", synth: p(0.3, 0.8, 0.12, 0.75, 0.5, 0.1, 0.15) },
    { name: "Organ", synth: p(1.0, 0.55, 0.5, 0.3, 0.25, 0.3, 0.1, { sub: 0.4 }) },
    { name: "Chip", synth: p(1.0, 1.0, 0.4, 0.25, 0, 0, 0) },
    { name: "Wobble", synth: p(0.67, 0.25, 0.5, 0.5, 0.3, 0.75, 0.5, { sub: 0.5, resonance: 0.6, mono: true, octave: -1 }) },
    { name: "Whistle", synth: p(0.0, 0.9, 0.6, 0.45, 0, 0.35, 0) }
]

// The same sound, a little different: each control nudged by up to `amount` either way. Pressed a few times, it walks
// away from where it started, so a sound close to the one wanted can be found by ear. `macros`: another instrument's
// controls (fm_presets.js), else the synth's.
function vary(s, amount, macros) {
    var ms = macros || MACROS
    var out = {}
    for (var k in s) out[k] = s[k]
    for (var i = 0; i < ms.length; i++) {
        var m = ms[i]
        out[m] = Math.max(0, Math.min(1, s[m] + (Math.random() * 2 - 1) * amount))
    }
    return out
}

// The preset whose controls are closest to these: its name shows, dimmed, once a sound has been turned away from it.
// `list`, `macros` and `key`: another instrument's presets (fm_presets.js: LIST, MACROS, "fm"), else the synth's.
function nearest(s, list, macros, key) {
    var ls = list || LIST, ms = macros || MACROS, kk = key || "synth"
    var best = null, bestD = 1e9
    for (var i = 0; i < ls.length; i++) {
        var d = 0
        for (var j = 0; j < ms.length; j++) d += Math.pow(ls[i][kk][ms[j]] - s[ms[j]], 2)
        if (d < bestD) { bestD = d; best = ls[i] }
    }
    return { name: best ? best.name : "", exact: bestD < 1e-6 }
}
return { MACROS, p, LIST, vary, nearest };
})();
