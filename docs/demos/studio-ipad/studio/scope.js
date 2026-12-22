// Copied from plugins/studio/app/scope.js on 23.12.2026 (a QML library a page can't load), as Scope here: not kept in step.
"use strict";
const Scope = (() => {
// The synth page's picture of the sound (SoundScope.qml), worked out cheaply (#5376). The picture is synthrows.js's
// lanes, the same points as lane() gives, but a knob's turn redrew it every frame and its ~1600 calls of lane() (each
// making closures and an array) took 7–8 ms of the window's thread a frame, most of a 120 Hz frame. Here the same sums
// run inline, and each layer has a key of only what it reads, so a layer a knob doesn't change isn't drawn again: a
// Brightness knob redraws only its curve, not the wave.

var TOP = 6                                 // the room left over and under the drawing (px)

// What the wave reads of a mapped sound: the loudness lane and the tone's
var WAVE_READS = ["attack", "decay", "sustain", "release", "tremDepth", "tremHz", "wave", "shift", "shiftTime"]
// What each curve reads (the lanes of synthrows.js); Tone and Width draw none
var CURVE_READS = {
    loud: ["attack", "decay", "sustain", "release", "tremDepth", "tremHz"],
    bright: ["fenvAttack", "fenvDecay", "cutoff", "fenvOct", "filterHz", "filterOct"],
    pitch: ["vibFade", "bend", "bendTime", "vibHz", "vibCents"]
}

function keyOf(m, reads) {
    if (!m) return ""
    let s = ""
    for (let i = 0; i < reads.length; i++) s += m[reads[i]] + ","
    return s
}
function waveKey(m) { return keyOf(m, WAVE_READS) }
function curveKey(id, m) { return CURVE_READS[id] ? id + ":" + keyOf(m, CURVE_READS[id]) : "" }
function hasCurve(id) { return CURVE_READS[id] !== undefined }

// The steps the wave and a curve are drawn in: their points are one more
function waveSteps(W) { return Math.max(60, Math.round(W / 2)) * 3 }
function curveSteps(W) { return Math.max(60, Math.round(W / 2)) }

// One note's loudness at t (synthrows.js adsr times the tremolo), with atHold its envelope where the key went up
function loudAt(m, t, hold, atHold) {
    let env
    if (t < hold) env = t < m.attack ? t / Math.max(m.attack, 1e-4)
                                     : m.sustain + (1 - m.sustain) * Math.exp(-6.9 * (t - m.attack) / Math.max(m.decay, 1e-4))
    else env = atHold * Math.exp(-6.9 * (t - hold) / Math.max(m.release, 1e-4))
    if (m.tremDepth > 0) env *= 1 - m.tremDepth * (0.5 - 0.5 * Math.sin(2 * Math.PI * m.tremHz * t))
    return env
}
function envAtHold(attack, decay, sustain, hold) {
    return hold < attack ? hold / Math.max(attack, 1e-4)
                         : sustain + (1 - sustain) * Math.exp(-6.9 * (hold - attack) / Math.max(decay, 1e-4))
}

// The wave's points as y's (x is i / steps of the width): its shape (Tone, as far fewer cycles than real so the
// shape shows) inside its loudness, as SoundScope.qml drew it with lane()
function wave(m, W, H, total, hold) {
    const N = waveSteps(W)
    const cycles = Math.max(20, Math.round(W / 9))
    const mid = H / 2, half = H / 2 - TOP, atHold = envAtHold(m.attack, m.decay, m.sustain, hold)
    const shiftT = Math.max(m.shiftTime, 1e-4)
    const ys = new Array(N + 1)
    for (let i = 0; i <= N; i++) {
        const t = i / N * total
        const a = loudAt(m, t, hold, atHold)
        const tone = m.wave + m.shift * (1 - Math.exp(-6.9 * t / shiftT))
        const w = (tone < 0 ? 0 : tone > 1 ? 1 : tone) * 3
        const ph = (t / total * cycles) % 1
        const k = Math.min(2, Math.floor(w)), f = w - k
        const y0 = shape(k, ph), y1 = shape(k + 1, ph)
        ys[i] = mid - (y0 * (1 - f) + y1 * f) * a * half
    }
    return ys
}
// Sine, triangle, saw and square at phase ph
function shape(k, ph) {
    if (k === 0) return Math.sin(2 * Math.PI * ph)
    if (k === 1) return 1 - 4 * Math.abs(ph - 0.5)
    if (k === 2) return 1 - 2 * ph
    return ph < 0.5 ? 1 : -1
}

// A curve's points (0–1 of the drawing's height, as lane() gives them; x is i / steps of the width) for id loud, bright or pitch
function curve(id, m, W, total, hold) {
    const N = curveSteps(W)
    const vs = new Array(N + 1)
    if (id === "loud") {
        const atHold = envAtHold(m.attack, m.decay, m.sustain, hold)
        for (let i = 0; i <= N; i++) vs[i] = loudAt(m, i / N * total, hold, atHold)
    } else if (id === "bright") {
        const rest = Rows.cutoffKnob(m.cutoff), fa = m.fenvAttack, fd = Math.max(m.fenvDecay, 1e-4)
        const atHold = envAtHold(fa, m.fenvDecay, 0, hold)
        for (let i = 0; i <= N; i++) {
            const t = i / N * total
            let env
            if (t < hold) env = t < fa ? t / Math.max(fa, 1e-4) : Math.exp(-6.9 * (t - fa) / fd)
            else env = atHold * Math.exp(-6.9 * (t - hold) / fd)
            const v = rest + (env * m.fenvOct + Math.sin(2 * Math.PI * m.filterHz * t) * m.filterOct) / 8.3
            vs[i] = v < 0 ? 0 : v > 1 ? 1 : v
        }
    } else {
        const bt = Math.max(m.bendTime, 1e-4)
        for (let i = 0; i <= N; i++) {
            const t = i / N * total
            const fade = m.vibFade > 0 ? Math.min(1, t / m.vibFade) : 1
            const st = m.bend * Math.exp(-6.9 * t / bt) + Math.sin(2 * Math.PI * m.vibHz * t) * m.vibCents * fade / 100
            vs[i] = 0.5 + 0.5 * Math.sign(st) * Math.sqrt(Math.min(1, Math.abs(st) / Rows.BEND_SEMI))
        }
    }
    return vs
}
return { TOP, WAVE_READS, CURVE_READS, keyOf, waveKey, curveKey, hasCurve, waveSteps, curveSteps, loudAt, envAtHold, wave, shape, curve };
})();
