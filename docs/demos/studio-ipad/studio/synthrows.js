// Copied from plugins/studio/app/synthrows.js on 23.12.2026 (a QML library a page can't load), as Rows here: not kept in step.
"use strict";
const Rows = (() => {
// The synth's rows (#5364): its sound by what is heard over one note's life, Loudness, Brightness, Pitch, Tone and
// Width, each a few knobs (0–1) that set one of the engine's numbers outright (engine/src/synth_rows.rs, the same curves
// here). A knob a song hasn't set (every song and preset from before the rows) shows where the macros (Wave, Bright,
// Shape …, presets.js) put it, worked out as the engine's synth_map.rs does; synth_rows_fixture.json holds the engine's
// answers for the presets, and synthrows_test.py checks these against it.

// ---- The curves (synth_rows.rs)

function span(lo, octs) {
    return {
        at: v => lo * Math.pow(2, clamp(v) * octs),
        knob: x => clamp(Math.log2(Math.max(x, 1e-9) / lo) / octs)
    }
}
var RISE = span(0.001, 12)
var FALL = span(0.012, 10)       // up to 12 s: the macros' longest tail is 11.3 s
var RATE = span(0.1, 7)
var SLIDE = span(0.005, 9)
var PEAK_OCT = 6, FILTER_WOBBLE_OCT = 3, BEND_SEMI = 12, VIBRATO_CENTS = 50, FADE_SECS = 3, DETUNE_CENTS = 40
var MAX_UNISON = 5

function clamp(v) { return Math.max(0, Math.min(1, v)) }
function lerp(a, b, t) { return a + (b - a) * t }
function cutoff(v) { return 60 * Math.pow(2, clamp(v) * 8.3) }
function cutoffKnob(hz) { return clamp(Math.log2(hz / 60) / 8.3) }
function edge(v) { return Math.max(0.3, 2 - 1.7 * Math.pow(clamp(v), 0.7)) }
function edgeKnob(k) { return Math.pow(clamp((2 - k) / 1.7), 1 / 0.7) }
function drive(v) { return 1 + Math.pow(clamp(v), 2) * 8 }
function driveKnob(d) { return Math.min(1, Math.sqrt(Math.max(0, (d - 1) / 8))) }

// ---- What a setting makes: the macros as synth_map.rs, then the rows' knobs set over them as synth_rows.rs

// The engine's defaults (project.rs SynthParams): a key a song leaves out is at these
var DEFAULTS = { wave: 0.67, bright: 0.55, shape: 0.3, length: 0.5, width: 0.3, motion: 0, bite: 0.3, sub: 0,
                 resonance: 0.2, glide: 0 }

function mapped(given) {
    const p = Object.assign({}, DEFAULTS, given)
    const c = clamp
    const shape = c(p.shape), length = c(p.length), bright = c(p.bright), bite = c(p.bite)
    const width = c(p.width), motion = c(p.motion)
    const m = Math.pow(2, (length - 0.5) * 5)
    let attack, decay, sustain, release
    if (shape <= 0.5) {
        const u = shape * 2
        attack = 0.002 + 0.008 * u; decay = (0.25 + 0.6 * (1 - u)) * m; sustain = Math.pow(u, 1.5); release = (0.06 + 0.25 * u) * m
    } else {
        const u = (shape - 0.5) * 2
        attack = 0.005 + 1.2 * u * u * Math.sqrt(m); decay = 0.5 * m; sustain = 1 - 0.25 * u; release = (0.3 + 1.7 * u) * m
    }
    const lfo = 0.4 + motion * 5.5
    const o = {
        wave: c(p.wave), unison: Math.min(MAX_UNISON, 1 + Math.round(width * 4)), detune: width * 22, spread: width,
        sub: c(p.sub), cutoff: 60 * Math.pow(2, bright * 8.3), keyTrack: 0.6,
        resK: Math.max(0.3, 2 - 1.85 * Math.pow(c(p.resonance), 0.7) - 0.35 * bite),
        attack: attack, decay: decay, sustain: sustain, release: release,
        fenvOct: bite * 4.5, fenvDecay: lerp(0.08, 0.6, length), fenvAttack: Math.min(attack, 0.05),
        filterHz: lfo, filterOct: motion * 2, vibHz: lfo, vibCents: Math.pow(motion, 1.5) * 25, vibFade: 0,
        tremDepth: 0, tremHz: lfo, bend: 0, bendTime: 0.08, shift: 0, shiftTime: 1, noise: 0, panWobble: 0, panHz: lfo,
        drive: 1 + bite * bite * 8, glide: Math.pow(c(p.glide), 2) * 0.4
    }
    const set = (k, f) => { if (p[k] !== undefined && p[k] !== null) f(clamp(p[k])) }
    set("ampRise", v => o.attack = RISE.at(v))
    set("ampFall", v => o.decay = FALL.at(v))
    set("ampHold", v => o.sustain = v)
    set("ampTail", v => o.release = FALL.at(v))
    set("ampWobble", v => o.tremDepth = v)
    set("ampSpeed", v => o.tremHz = RATE.at(v))
    set("cutRest", v => o.cutoff = cutoff(v))
    set("cutEdge", v => o.resK = edge(v))
    set("cutPeak", v => o.fenvOct = v * PEAK_OCT)
    set("cutRise", v => o.fenvAttack = RISE.at(v))
    set("cutFall", v => o.fenvDecay = FALL.at(v))
    set("cutWobble", v => o.filterOct = v * FILTER_WOBBLE_OCT)
    set("cutSpeed", v => o.filterHz = RATE.at(v))
    set("cutFollow", v => o.keyTrack = v)
    set("pitchBend", v => o.bend = (v - 0.5) * 2 * BEND_SEMI)
    set("pitchSlide", v => o.bendTime = SLIDE.at(v))
    set("pitchWobble", v => o.vibCents = v * v * VIBRATO_CENTS)
    set("pitchSpeed", v => o.vibHz = RATE.at(v))
    set("pitchFade", v => o.vibFade = v * v * FADE_SECS)
    set("toneShift", v => o.shift = (v - 0.5) * 2)
    set("toneOver", v => o.shiftTime = FALL.at(v))
    set("toneGrit", v => o.drive = drive(v))
    set("toneNoise", v => o.noise = v)
    set("widthVoices", v => o.unison = Math.min(MAX_UNISON, 1 + Math.round(v * (MAX_UNISON - 1))))
    set("widthDetune", v => o.detune = v * DETUNE_CENTS)
    set("widthSpread", v => o.spread = v)
    set("widthWobble", v => o.panWobble = v)
    set("widthSpeed", v => o.panHz = RATE.at(v))
    return o
}

// Where each row's knob stands for a mapped sound (synth_rows.rs knobs)
function knobsOf(m) {
    return {
        ampRise: RISE.knob(m.attack), ampFall: FALL.knob(m.decay), ampHold: m.sustain, ampTail: FALL.knob(m.release),
        ampWobble: m.tremDepth, ampSpeed: RATE.knob(m.tremHz),
        cutRest: cutoffKnob(m.cutoff), cutEdge: edgeKnob(m.resK), cutPeak: Math.min(1, m.fenvOct / PEAK_OCT),
        cutRise: RISE.knob(m.fenvAttack), cutFall: FALL.knob(m.fenvDecay),
        cutWobble: Math.min(1, m.filterOct / FILTER_WOBBLE_OCT), cutSpeed: RATE.knob(m.filterHz), cutFollow: m.keyTrack,
        pitchBend: m.bend / BEND_SEMI / 2 + 0.5, pitchSlide: SLIDE.knob(m.bendTime),
        pitchWobble: Math.min(1, Math.sqrt(m.vibCents / VIBRATO_CENTS)), pitchSpeed: RATE.knob(m.vibHz),
        pitchFade: Math.min(1, Math.sqrt(m.vibFade / FADE_SECS)),
        toneShift: m.shift / 2 + 0.5, toneOver: FALL.knob(m.shiftTime), toneGrit: driveKnob(m.drive), toneNoise: m.noise,
        widthVoices: (m.unison - 1) / (MAX_UNISON - 1), widthDetune: Math.min(1, m.detune / DETUNE_CENTS),
        widthSpread: m.spread, widthWobble: m.panWobble, widthSpeed: RATE.knob(m.panHz)
    }
}

// A tile's knobs in two lines (SynthRows.qml): its columns, at most four, and all the tiles' side by side
function tileColumns(row) { return Math.min(4, Math.ceil(row.knobs.length / 2)) }
function allColumns() { return ROWS.reduce((a, r) => a + tileColumns(r), 0) }

// Every row knob's key that the song keeps only once it is turned (the rest, wave, sub and glide, it always has)
var ROW_KEYS = ["ampRise", "ampFall", "ampHold", "ampTail", "ampWobble", "ampSpeed", "cutRest", "cutEdge", "cutPeak",
                "cutRise", "cutFall", "cutWobble", "cutSpeed", "cutFollow", "pitchBend", "pitchSlide", "pitchWobble",
                "pitchSpeed", "pitchFade", "toneShift", "toneOver", "toneGrit", "toneNoise", "widthVoices",
                "widthDetune", "widthSpread", "widthWobble", "widthSpeed"]

// Where each knob stands with none of the rows' set: its preset's place, which a double-click puts it back to (wave,
// sub and glide have no preset place of their own: their defaults)
function presetKnobs(s) {
    const bare = {}
    for (const k in s) if (ROW_KEYS.indexOf(k) < 0) bare[k] = s[k]
    const o = knobsOf(mapped(bare))
    o.wave = DEFAULTS.wave; o.sub = DEFAULTS.sub; o.glide = DEFAULTS.glide
    return o
}

// A knob turned to its preset's place is no longer kept (null): the song then follows the preset's macros again
function keep(s, k, v) {
    if (ROW_KEYS.indexOf(k) < 0) return v
    return Math.abs(v - presetKnobs(s)[k]) < 1e-4 ? null : v
}

// Whether any row knob is set: the sound is then no longer a preset's as it was
function turned(s) {
    for (const k of ROW_KEYS) if (s[k] !== undefined && s[k] !== null) return true
    return false
}

// What knob k shows for setting s (0–1)
function value(s, k, knobs) {
    if (s[k] !== undefined && s[k] !== null) return clamp(s[k])
    if (k === "wave" || k === "sub" || k === "glide") return clamp(DEFAULTS[k])
    return clamp((knobs || knobsOf(mapped(s)))[k])
}

// ---- The words

function secs(t) { return t < 0.1 ? Math.round(t * 1000) + " ms" : t < 10 ? t.toFixed(t < 1 ? 2 : 1) + " s" : Math.round(t) + " s" }
function hz(f) { return f < 1000 ? Math.round(f) + " Hz" : (f / 1000).toFixed(f < 10000 ? 1 : 0) + " kHz" }
function rate(f) { return f.toFixed(f < 10 ? 1 : 0) + " Hz" }
function pct(v) { return Math.round(v * 100) + " %" }
function signed(v, unit, digits) { return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(digits || 0) + " " + unit }
var WAVES = ["Sine", "Triangle", "Saw", "Square"]
function waveName(w) {
    const x = clamp(w) * 3, i = Math.round(x)
    return Math.abs(x - i) < 0.12 ? WAVES[i] : WAVES[Math.floor(x)] + "–" + WAVES[Math.min(3, Math.floor(x) + 1)]
}

// The rows, top to bottom: their knobs (the Launchkey's 1–8 in order), what each shows in its units (centred: one
// whose middle is none, filled from 12 o'clock), a colour of their own and a line of what the row does now
var ROWS = [
    { id: "loud", name: "Loudness", colour: "#c77dff", knobs: [
        { k: "ampRise", label: "Rise", text: m => secs(m.attack) },
        { k: "ampFall", label: "Fall", text: m => secs(m.decay) },
        { k: "ampHold", label: "Hold", text: m => pct(m.sustain) },
        { k: "ampTail", label: "Tail", text: m => secs(m.release) },
        { k: "ampWobble", label: "Wobble", text: m => m.tremDepth > 0 ? pct(m.tremDepth) : "Off" },
        { k: "ampSpeed", label: "Speed", text: m => rate(m.tremHz) }
    ], summary: m => secs(m.attack) + " in · " + secs(m.release) + " tail" + (m.tremDepth > 0 ? " · tremolo" : "") },
    { id: "bright", name: "Brightness", colour: "#ff9f43", knobs: [
        { k: "cutRest", label: "Rest", text: m => hz(m.cutoff) },
        { k: "cutEdge", label: "Edge", text: m => pct(edgeKnob(m.resK)) },
        { k: "cutPeak", label: "Peak", text: m => signed(m.fenvOct, "oct", 1) },
        { k: "cutRise", label: "Rise", text: m => secs(m.fenvAttack) },
        { k: "cutFall", label: "Fall", text: m => secs(m.fenvDecay) },
        { k: "cutFollow", label: "Follow", text: m => pct(m.keyTrack) },
        { k: "cutWobble", label: "Wobble", text: m => m.filterOct > 0 ? signed(m.filterOct, "oct", 1).replace("+", "±") : "Off" },
        { k: "cutSpeed", label: "Speed", text: m => rate(m.filterHz) }
    ], summary: m => hz(m.cutoff) + (m.fenvOct > 0.05 ? ", opens " + signed(m.fenvOct, "oct", 1) : "") + (m.filterOct > 0 ? " · wah" : "") },
    { id: "pitch", name: "Pitch", colour: "#3fc9b0", knobs: [
        { k: "pitchBend", label: "Bend", centred: true, text: m => Math.abs(m.bend) < 0.05 ? "None" : signed(m.bend, "st", 1) },
        { k: "pitchSlide", label: "Slide", text: m => secs(m.bendTime) },
        { k: "glide", label: "Glide", text: m => m.glide > 0 ? secs(m.glide) : "Off" },
        { k: "pitchWobble", label: "Wobble", text: m => m.vibCents > 0.05 ? Math.round(m.vibCents) + " ct" : "Off" },
        { k: "pitchSpeed", label: "Speed", text: m => rate(m.vibHz) },
        { k: "pitchFade", label: "Fade in", text: m => m.vibFade > 0 ? secs(m.vibFade) : "At once" }
    ], summary: m => [Math.abs(m.bend) >= 0.05 ? "bends " + signed(m.bend, "st", 1) : "",
                      m.vibCents > 0.05 ? "vibrato " + Math.round(m.vibCents) + " ct" : "",
                      m.glide > 0 ? "glides" : ""].filter(x => x).join(" · ") || "steady" },
    { id: "tone", name: "Tone", colour: "#5fa8ff", knobs: [
        { k: "wave", label: "Wave", text: m => waveName(m.wave) },
        { k: "toneShift", label: "Shift", centred: true, text: m => Math.abs(m.shift) < 0.02 ? "None" : "→ " + waveName(clamp(m.wave + m.shift)) },
        { k: "toneOver", label: "Over", text: m => secs(m.shiftTime) },
        { k: "toneGrit", label: "Grit", text: m => pct(driveKnob(m.drive)) },
        { k: "sub", label: "Sub", text: m => m.sub > 0 ? pct(m.sub) : "Off" },
        { k: "toneNoise", label: "Noise", text: m => m.noise > 0 ? pct(m.noise) : "Off" }
    ], summary: m => waveName(m.wave) + (Math.abs(m.shift) >= 0.02 ? " → " + waveName(clamp(m.wave + m.shift)) : "")
                   + (m.sub > 0 ? " · sub" : "") + (m.noise > 0 ? " · noise" : "") },
    { id: "width", name: "Width", colour: "#7bd88f", knobs: [
        { k: "widthVoices", label: "Voices", text: m => String(m.unison) },
        { k: "widthDetune", label: "Detune", text: m => Math.round(m.detune) + " ct" },
        { k: "widthSpread", label: "Spread", text: m => pct(m.spread) },
        { k: "widthWobble", label: "Wobble", text: m => m.panWobble > 0 ? pct(m.panWobble) : "Off" },
        { k: "widthSpeed", label: "Speed", text: m => rate(m.panHz) }
    ], summary: m => (m.unison > 1 ? m.unison + " voices · " + Math.round(m.detune) + " ct" : "one voice")
                   + (m.panWobble > 0 ? " · drifts" : "") }
]

// The knob keys a row turns, for a MIDI keyboard's knobs 1–8 (Recorder.qml)
function rowKeys(i) { return ROWS[Math.max(0, Math.min(ROWS.length - 1, i))].knobs.map(k => k.k) }

// ---- Each row over one note held `hold` seconds: its value at t (0–1 of the row's height), for its lane

function adsr(a, d, s, r, t, hold) {
    const at = tt => tt < a ? tt / Math.max(a, 1e-4) : s + (1 - s) * Math.exp(-6.9 * (tt - a) / Math.max(d, 1e-4))
    if (t < hold) return at(t)
    return at(hold) * Math.exp(-6.9 * (t - hold) / Math.max(r, 1e-4))
}

function lane(id, m, t, hold) {
    const sin = (f) => Math.sin(2 * Math.PI * f * t)
    if (id === "loud") {
        const trem = m.tremDepth > 0 ? 1 - m.tremDepth * (0.5 - 0.5 * sin(m.tremHz)) : 1
        return adsr(m.attack, m.decay, m.sustain, m.release, t, hold) * trem
    }
    if (id === "bright") {
        const env = adsr(m.fenvAttack, m.fenvDecay, 0, m.fenvDecay, t, hold)
        return clamp(cutoffKnob(m.cutoff) + (env * m.fenvOct + sin(m.filterHz) * m.filterOct) / 8.3)
    }
    if (id === "pitch") {
        // Semitones off the note, drawn on a square-root scale so a vibrato of cents shows beside a bend of semitones
        const fade = m.vibFade > 0 ? Math.min(1, t / m.vibFade) : 1
        const st = m.bend * Math.exp(-6.9 * t / Math.max(m.bendTime, 1e-4)) + sin(m.vibHz) * m.vibCents * fade / 100
        return 0.5 + 0.5 * Math.sign(st) * Math.sqrt(Math.min(1, Math.abs(st) / BEND_SEMI))
    }
    if (id === "tone") return clamp(m.wave + m.shift * (1 - Math.exp(-6.9 * t / Math.max(m.shiftTime, 1e-4))))
    // width: the stack's spread, swinging with its wobble
    return clamp(0.15 + 0.7 * m.spread * Math.min(1, (m.unison - 1) / 2 + 0.3) + 0.15 * m.panWobble * sin(m.panHz))
}

// The same sound a little different: every row knob nudged by up to `amount` either way (presets.js vary for the
// macros); the row knobs a song didn't have are then set, at where they were plus the nudge
function vary(s, amount) {
    const k = knobsOf(mapped(s)), out = {}
    for (const r of ROWS)
        for (const kn of r.knobs) out[kn.k] = clamp(value(s, kn.k, k) + (Math.random() * 2 - 1) * amount)
    // Voices in whole steps would jump, and Wave and Shift pick whole waves (wavesteps.js): left as they are
    delete out.widthVoices
    delete out.wave
    delete out.toneShift
    return out
}
return { span, RISE, FALL, RATE, SLIDE, PEAK_OCT, MAX_UNISON, clamp, lerp, cutoff, cutoffKnob, edge, edgeKnob, drive, driveKnob, DEFAULTS, mapped, knobsOf, tileColumns, allColumns, ROW_KEYS, presetKnobs, keep, turned, value, secs, hz, rate, pct, signed, WAVES, waveName, ROWS, rowKeys, adsr, lane, vary };
})();
