// Copied from plugins/studio/app/wavesteps.js on 23.12.2026 (a QML library a page can't load), as Steps here: not kept in step.
"use strict";
const Steps = (() => {
// The synth's Wave and Shift as steps (#5377): each picks a waveform, not a place on a morph. The engine still morphs
// (dsp.rs morph: wave 0–1 from sine through triangle and saw to square), so a step is a whole wave, 0, 1/3, 2/3 or 1.
// Shift keeps its engine meaning (toneShift: the wave moves by (v − 0.5) × 2 over Over's time), but is picked as the
// wave it moves to: None, or Sine … Square. A song or preset with a wave between two (Keys 0.4, Lead 0.85) keeps
// sounding as it did until Wave is turned: the selector lights its nearest step, the words under it say the blend.

var WAVES = Rows.WAVES                       // Sine, Triangle, Saw, Square
var KEYS = ["wave", "toneShift"]

function stepped(k) { return KEYS.indexOf(k) >= 0 }
// Wave: the four waves; Shift: None, then the four
function count(k) { return k === "wave" ? WAVES.length : WAVES.length + 1 }

// The nearest whole wave of a 0–1 wave
function waveStep(w) { return Math.round(Rows.clamp(w) * (WAVES.length - 1)) }

// The shift smaller than half a step is none: the wave stays as it is
var NONE_UNDER = 0.5 / (WAVES.length - 1)

// The step a setting stands on: the wave's, or the shift's (0 none, 1 + the wave it moves to)
function step(s, k) {
    const w = Rows.value(s, "wave")
    if (k === "wave") return waveStep(w)
    const shift = (Rows.value(s, "toneShift") - 0.5) * 2
    if (Math.abs(shift) < NONE_UNDER) return 0
    const to = waveStep(w + shift)
    return to === waveStep(w) ? 0 : to + 1
}

// A step as a knob's 0–1 place (a MIDI knob's, the dial's pointer), and back
function pos(s, k) { return step(s, k) / (count(k) - 1) }
function fromPos(k, v) { return Math.round(Rows.clamp(v) * (count(k) - 1)) }

// The song's changes for step i of k. A new wave keeps the shift's target wave (Shift → Square stays → Square), or
// drops the shift when the target is the new wave itself; a shift to the wave it has is none. toneShift goes through
// Rows.keep, so none is the preset's place (null): the song follows the macros again, as a double click would.
function set(s, k, i) {
    const n = count(k), at = Math.max(0, Math.min(n - 1, Math.round(i)))
    const o = {}
    if (k === "wave") {
        const w = at / (WAVES.length - 1)
        o.wave = w
        const sh = step(s, "toneShift")
        if (sh > 0) o.toneShift = Rows.keep(s, "toneShift", sh - 1 === at ? 0.5 : ((sh - 1) / (WAVES.length - 1) - w) / 2 + 0.5)
        return o
    }
    const w = Rows.value(s, "wave")
    o.toneShift = Rows.keep(s, "toneShift", at === 0 || at - 1 === waveStep(w) ? 0.5 : ((at - 1) / (WAVES.length - 1) - w) / 2 + 0.5)
    return o
}

// Whether it stands exactly on its step: not an old song's blend of two waves, or a shift too small to light one
// (StepDial lets a click on the lit step snap it then)
function exact(s, k) {
    const o = Object.assign({}, s, set(s, k, step(s, k)))
    return Math.abs(Rows.value(o, k) - Rows.value(s, k)) < 1e-6
}

// A step's name: the wave, or where the shift goes
function name(k, i) {
    if (k === "wave") return WAVES[i]
    return i === 0 ? "None" : "→ " + WAVES[i - 1]
}
// The icon each step draws (StepDial.qml): a wave's name in lower case, or "none"
function icons(k) {
    const w = WAVES.map(x => x.toLowerCase())
    return k === "wave" ? w : ["none"].concat(w)
}
return { WAVES, KEYS, stepped, count, waveStep, NONE_UNDER, step, pos, fromPos, set, exact, name, icons };
})();
