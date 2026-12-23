// Copied from plugins/studio/app/effects.js on 23.12.2026 (a QML library a page can't load), as Effects here: not kept in step.
"use strict";
const Effects = (() => {
// A track's effects (#5299): what each one is called, its knobs in the engine's order (engine/src/fx_kinds.rs) and its
// presets, the first of which is what "+ Effect" adds. A knob is 0–1 and named for what is heard; `show` gives its
// value in units for the tooltip (the engine's own mapping, fx_*.rs, kept the same by hand). LIST and CHAINS are read
// by the engine's tests (engine/src/fx_test.rs: every type and knob known, each preset renders), so they stay plain
// JSON: quoted keys, no comments inside, and the `show` functions live in SHOW below, apart from them.

var LIST = [
    { "type": "eq", "name": "EQ", "knobs": [
        { "k": "low", "label": "Low" }, { "k": "mid", "label": "Mid" }, { "k": "focus", "label": "Focus" }, { "k": "high", "label": "High" } ],
      "presets": [
        { "name": "Flat", "params": { "low": 0.5, "mid": 0.5, "focus": 0.5, "high": 0.5 } },
        { "name": "Brighter", "params": { "low": 0.5, "mid": 0.5, "focus": 0.5, "high": 0.72 } },
        { "name": "Warmer", "params": { "low": 0.64, "mid": 0.56, "focus": 0.25, "high": 0.35 } },
        { "name": "Telephone", "params": { "low": 0, "mid": 0.85, "focus": 0.55, "high": 0 } },
        { "name": "Scooped", "params": { "low": 0.66, "mid": 0.28, "focus": 0.45, "high": 0.66 } },
        { "name": "Less mud", "params": { "low": 0.42, "mid": 0.36, "focus": 0.22, "high": 0.55 } } ] },
    { "type": "compressor", "name": "Compressor", "knobs": [
        { "k": "amount", "label": "Amount" }, { "k": "punch", "label": "Punch" }, { "k": "release", "label": "Release" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Gentle", "params": { "amount": 0.3, "punch": 0.4, "release": 0.5, "mix": 1 } },
        { "name": "Punchy drums", "params": { "amount": 0.62, "punch": 0.7, "release": 0.25, "mix": 1 } },
        { "name": "Squash", "params": { "amount": 0.95, "punch": 0.05, "release": 0.4, "mix": 1 } },
        { "name": "Glue", "params": { "amount": 0.42, "punch": 0.55, "release": 0.65, "mix": 1 } },
        { "name": "Parallel", "params": { "amount": 0.9, "punch": 0.2, "release": 0.3, "mix": 0.45 } } ] },
    { "type": "drive", "name": "Drive", "knobs": [
        { "k": "drive", "label": "Drive" }, { "k": "tone", "label": "Tone" }, { "k": "character", "label": "Character" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Warm", "params": { "drive": 0.25, "tone": 0.65, "character": 0, "mix": 1 } },
        { "name": "Tape", "params": { "drive": 0.35, "tone": 0.5, "character": 0.12, "mix": 0.75 } },
        { "name": "Crunch", "params": { "drive": 0.55, "tone": 0.55, "character": 0.5, "mix": 1 } },
        { "name": "Fuzz", "params": { "drive": 0.85, "tone": 0.45, "character": 1, "mix": 1 } },
        { "name": "Grit", "params": { "drive": 0.7, "tone": 0.7, "character": 0.6, "mix": 0.4 } } ] },
    { "type": "chorus", "name": "Chorus", "knobs": [
        { "k": "depth", "label": "Depth" }, { "k": "speed", "label": "Speed" }, { "k": "width", "label": "Width" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Subtle", "params": { "depth": 0.3, "speed": 0.3, "width": 0.6, "mix": 0.4 } },
        { "name": "Lush", "params": { "depth": 0.6, "speed": 0.25, "width": 1, "mix": 0.5 } },
        { "name": "Shimmer", "params": { "depth": 0.35, "speed": 0.6, "width": 0.8, "mix": 0.45 } },
        { "name": "Vibrato", "params": { "depth": 0.45, "speed": 0.55, "width": 0, "mix": 1 } } ] },
    { "type": "phaser", "name": "Phaser", "knobs": [
        { "k": "depth", "label": "Depth" }, { "k": "speed", "label": "Speed" }, { "k": "feedback", "label": "Feedback" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Slow sweep", "params": { "depth": 0.6, "speed": 0.2, "feedback": 0.3, "mix": 0.5 } },
        { "name": "Swirl", "params": { "depth": 0.75, "speed": 0.5, "feedback": 0.55, "mix": 0.5 } },
        { "name": "Jet", "params": { "depth": 0.9, "speed": 0.15, "feedback": 0.8, "mix": 0.5 } },
        { "name": "Gentle", "params": { "depth": 0.4, "speed": 0.3, "feedback": 0.1, "mix": 0.35 } } ] },
    { "type": "flanger", "name": "Flanger", "knobs": [
        { "k": "depth", "label": "Depth" }, { "k": "speed", "label": "Speed" }, { "k": "feedback", "label": "Feedback" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Classic", "params": { "depth": 0.6, "speed": 0.25, "feedback": 0.5, "mix": 0.5 } },
        { "name": "Jet plane", "params": { "depth": 0.9, "speed": 0.1, "feedback": 0.8, "mix": 0.5 } },
        { "name": "Metallic", "params": { "depth": 0.25, "speed": 0.4, "feedback": 0.85, "mix": 0.5 } },
        { "name": "Soft", "params": { "depth": 0.5, "speed": 0.3, "feedback": 0.2, "mix": 0.35 } } ] },
    { "type": "filter", "name": "Filter", "knobs": [
        { "k": "cutoff", "label": "Cutoff" }, { "k": "resonance", "label": "Resonance" }, { "k": "type", "label": "Type" },
        { "k": "motion", "label": "Motion" }, { "k": "speed", "label": "Speed" } ],
      "presets": [
        { "name": "Darker", "params": { "cutoff": 0.6, "resonance": 0.15, "type": 0, "motion": 0, "speed": 0.4 } },
        { "name": "Wobble", "params": { "cutoff": 0.5, "resonance": 0.55, "type": 0, "motion": 0.5, "speed": 0.55 } },
        { "name": "Slow sweep", "params": { "cutoff": 0.55, "resonance": 0.4, "type": 0, "motion": 0.65, "speed": 0.15 } },
        { "name": "Thin", "params": { "cutoff": 0.45, "resonance": 0.1, "type": 1, "motion": 0, "speed": 0.4 } },
        { "name": "Radio", "params": { "cutoff": 0.62, "resonance": 0.35, "type": 0.5, "motion": 0, "speed": 0.4 } } ] },
    { "type": "bitcrusher", "name": "Bitcrusher", "knobs": [
        { "k": "crush", "label": "Crush" }, { "k": "downsample", "label": "Downsample" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Lo-fi", "params": { "crush": 0.45, "downsample": 0.3, "mix": 1 } },
        { "name": "8-bit", "params": { "crush": 0.57, "downsample": 0.45, "mix": 1 } },
        { "name": "Crushed", "params": { "crush": 0.85, "downsample": 0.6, "mix": 1 } },
        { "name": "Dusty", "params": { "crush": 0.72, "downsample": 0.2, "mix": 0.5 } } ] },
    { "type": "delay", "name": "Delay", "knobs": [
        { "k": "time", "label": "Time" }, { "k": "feedback", "label": "Feedback" }, { "k": "tone", "label": "Tone" },
        { "k": "spread", "label": "Spread" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Eighths", "params": { "time": 0.3, "feedback": 0.35, "tone": 0.6, "spread": 0, "mix": 0.3 } },
        { "name": "Slapback", "params": { "time": 0, "feedback": 0.05, "tone": 0.7, "spread": 0, "mix": 0.3 } },
        { "name": "Dotted eighths", "params": { "time": 0.5, "feedback": 0.4, "tone": 0.55, "spread": 0.5, "mix": 0.3 } },
        { "name": "Ping-pong", "params": { "time": 0.3, "feedback": 0.5, "tone": 0.6, "spread": 1, "mix": 0.35 } },
        { "name": "Dub", "params": { "time": 0.6, "feedback": 0.75, "tone": 0.25, "spread": 0.6, "mix": 0.4 } } ] },
    { "type": "reverb", "name": "Reverb", "knobs": [
        { "k": "size", "label": "Size" }, { "k": "decay", "label": "Decay" }, { "k": "tone", "label": "Tone" }, { "k": "mix", "label": "Mix" } ],
      "presets": [
        { "name": "Room", "params": { "size": 0.35, "decay": 0.35, "tone": 0.55, "mix": 0.25 } },
        { "name": "Hall", "params": { "size": 0.8, "decay": 0.65, "tone": 0.5, "mix": 0.3 } },
        { "name": "Plate", "params": { "size": 0.55, "decay": 0.55, "tone": 0.8, "mix": 0.3 } },
        { "name": "Small booth", "params": { "size": 0.1, "decay": 0.15, "tone": 0.4, "mix": 0.2 } },
        { "name": "Huge", "params": { "size": 1, "decay": 0.9, "tone": 0.45, "mix": 0.4 } } ] }
]

var CHAINS = [
    { "name": "Punchy drums", "effects": [ { "type": "compressor", "preset": "Punchy drums" }, { "type": "drive", "preset": "Warm" } ] },
    { "name": "Lo-fi drums", "effects": [ { "type": "bitcrusher", "preset": "Lo-fi" }, { "type": "eq", "preset": "Warmer" }, { "type": "compressor", "preset": "Glue" } ] },
    { "name": "Wide pad", "effects": [ { "type": "chorus", "preset": "Lush" }, { "type": "reverb", "preset": "Hall" } ] },
    { "name": "Dub echo", "effects": [ { "type": "filter", "preset": "Darker" }, { "type": "delay", "preset": "Dub" } ] },
    { "name": "Old radio", "effects": [ { "type": "eq", "preset": "Telephone" }, { "type": "drive", "preset": "Crunch" } ] }
]

// The tempo's note values Delay's Time steps through (in beats), as fx_space.rs DELAY_STEPS
var DELAY_STEPS = [0.25, 1 / 3, 0.375, 0.5, 2 / 3, 0.75, 1, 1.5, 2, 3, 4]
var DELAY_NAMES = ["1/16", "1/8 triplet", "1/16 dotted", "1/8", "1/4 triplet", "1/8 dotted", "1/4", "1/4 dotted", "1/2", "1/2 dotted", "1 bar"]

function exp(v, lo, hi) { return lo * Math.pow(hi / lo, v) }
function hz(f) { return f >= 1000 ? (f / 1000).toFixed(f >= 10000 ? 0 : 1) + " kHz" : Math.round(f) + " Hz" }
function db(v, span) { const d = (v - 0.5) * span; return (d > 0 ? "+" : "") + d.toFixed(1) + " dB" }
function pct(v) { return Math.round(v * 100) + " %" }
function ms(s) { return s >= 1 ? s.toFixed(1) + " s" : Math.round(s * 1000) + " ms" }

// Each knob's value in units, as the engine maps it (fx_tone.rs, fx_mod.rs, fx_space.rs)
var SHOW = {
    "eq": { "low": v => db(v, 24), "mid": v => db(v, 24), "high": v => db(v, 24), "focus": v => hz(exp(v, 200, 5000)) },
    "compressor": {
        "amount": v => v < 0.01 ? "Off" : Math.round(-36 * v) + " dB, " + (1 + 7 * v).toFixed(1) + ":1",
        "punch": v => ms((0.3 + 40 * v * v) / 1000) + " attack",
        "release": v => ms((30 + 770 * v * v) / 1000),
        "mix": pct },
    "drive": { "drive": v => "+" + Math.round(36 * v) + " dB", "tone": v => hz(exp(v, 1200, 20000)),
               "character": v => v < 0.25 ? "Warm" : v < 0.75 ? "Hard" : "Fuzz", "mix": pct },
    "chorus": { "depth": v => (8 * v).toFixed(1) + " ms", "speed": v => exp(v, 0.1, 5).toFixed(2) + " Hz",
                "width": pct, "mix": pct },
    "phaser": { "depth": v => (5 * v).toFixed(1) + " octaves", "speed": v => exp(v, 0.05, 4).toFixed(2) + " Hz",
                "feedback": pct, "mix": pct },
    "flanger": { "depth": v => (0.5 + 5 * v).toFixed(1) + " ms", "speed": v => exp(v, 0.05, 4).toFixed(2) + " Hz",
                 "feedback": pct, "mix": pct },
    "filter": { "cutoff": v => hz(exp(v, 40, 20000)), "resonance": pct,
                "type": v => v < 0.2 ? "Low-pass" : v < 0.4 ? "Low · band" : v < 0.6 ? "Band-pass" : v < 0.8 ? "Band · high" : "High-pass",
                "motion": v => (4 * v).toFixed(1) + " octaves", "speed": v => exp(v, 0.05, 8).toFixed(2) + " Hz" },
    "bitcrusher": { "crush": v => (16 - 14 * v).toFixed(1) + " bits",
                    "downsample": v => hz(48000 / (1 + 39 * v * v)), "mix": pct },
    "delay": { "time": v => DELAY_NAMES[Math.round(v * (DELAY_STEPS.length - 1))], "feedback": v => pct(0.9 * v),
               "tone": v => hz(exp(v, 800, 18000)), "spread": pct, "mix": pct },
    "reverb": { "size": pct, "decay": v => ms(0.3 + 7.7 * v * v), "tone": pct, "mix": pct }
}

function byType(type) {
    for (let i = 0; i < LIST.length; i++) if (LIST[i].type === type) return LIST[i]
    return null
}

function show(type, k, v) {
    const s = SHOW[type] && SHOW[type][k]
    return s ? s(v) : String(Math.round(v * 100))
}

// A new effect of a type: on, at its first preset (or the named one)
function make(type, presetName) {
    const d = byType(type)
    if (!d) return null
    let p = d.presets[0]
    for (let i = 0; i < d.presets.length; i++) if (d.presets[i].name === presetName) p = d.presets[i]
    return { "type": type, "on": true, "params": JSON.parse(JSON.stringify(p.params)) }
}

// The preset a setting is (all knobs within a hair), or -1
function presetIndex(fx) {
    const d = byType(fx.type)
    if (!d) return -1
    for (let i = 0; i < d.presets.length; i++) {
        const p = d.presets[i].params
        if (d.knobs.every(n => Math.abs((fx.params[n.k] !== undefined ? fx.params[n.k] : 0) - p[n.k]) < 0.005)) return i
    }
    return -1
}

// The preset nearest a setting turned away from one (the sum of the knobs' distances), for the list's faint frame
function nearestPreset(fx) {
    const d = byType(fx.type)
    if (!d) return -1
    let best = -1, bestDist = 1e9
    for (let i = 0; i < d.presets.length; i++) {
        const p = d.presets[i].params
        let dist = 0
        for (const n of d.knobs) dist += Math.abs((fx.params[n.k] !== undefined ? fx.params[n.k] : 0) - p[n.k])
        if (dist < bestDist) { bestDist = dist; best = i }
    }
    return best
}
return { LIST, CHAINS, DELAY_STEPS, DELAY_NAMES, exp, hz, db, pct, ms, SHOW, byType, show, make, presetIndex, nearestPreset };
})();
