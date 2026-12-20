.pragma library
.import "synthrows.js" as SynthRows
.import "wavesteps.js" as WaveSteps
.import "effects.js" as Effects
.import "mix.js" as Mix
.import "pieces.js" as Pieces

// A Komplete Kontrol A's display while a knob is touched or turned (#5417): its number, its name and its value in the
// words the screen gives it, then a bar of where it stands. The keyboard's screen is 21 letters a line (a49_display.rs),
// and the engine draws the bar from the block letters (█ and its eighths, ░ for the empty part).

var CHARS = 21

// The names on screen of a sampled track's knobs (SoundKnobs.qml) and an FM synth's (FmPanel.qml and its pad's two ways)
var SOUND = { bright: "Brightness", resonance: "Resonance", attack: "Attack", release: "Release", drive: "Drive", tune: "Tune" }
var FM = { bell: "Bell", length: "Length", width: "Width", motion: "Motion", bite: "Bite", tone: "Tone", shape: "Shape",
           glide: "Glide" }

// What target `tg` (Recorder.target's { kind, k }) is called, and its value v (0–1) in words, on track t; `row` the
// synth's row shown, whose knobs are named in its own words
function words(tg, t, v, row) {
    const w = rawWords(tg, t, v, row)
    return { label: w.label, value: plain(w.value) }
}
function rawWords(tg, t, v, row) {
    const pct = String(Math.round(v * 100))
    if (tg.kind === "mix") {
        const d = Mix.LIST.find(x => x.k === tg.k)
        return { label: d.label, value: Mix.shown(tg.k, d.min + v * (d.max - d.min)) }
    }
    // A drum kit's piece (#5431): Volume in dB, Pan as a track's
    if (tg.kind.indexOf("piece:") === 0) {
        const d = Pieces.LIST.find(x => x.k === tg.k)
        const shown = Pieces.shown(tg.k, d.min + v * (d.max - d.min))
        return { label: d.label, value: tg.k === "gain" ? shown + " dB" : shown }
    }
    if (tg.kind.indexOf("fx:") === 0) {
        const d = Effects.byType(tg.kind.split(":")[2])
        const kn = d ? d.knobs.find(x => x.k === tg.k) : null
        return { label: kn ? kn.label : tg.k, value: Effects.show(d ? d.type : "", tg.k, v) }
    }
    if (tg.kind === "sampled") return { label: SOUND[tg.k] || tg.k, value: pct }
    if (tg.kind === "fm") return { label: FM[tg.k] || tg.k, value: pct }
    const r = SynthRows.ROWS[row]
    const kn = r ? r.knobs.find(x => x.k === tg.k) : null
    if (!kn) return { label: tg.k, value: pct }
    // The row's words come from the whole setting, with this knob where it is now (maybe still waiting to be sent)
    const s = Object.assign({}, t.synth || {})
    // Wave and Shift: v is a step's place (#5377), which may move both
    // On the step it stands on it is as the song has it, a blend between two waves too (the tile's words)
    if (WaveSteps.stepped(tg.k)) {
        if (WaveSteps.fromPos(tg.k, v) !== WaveSteps.step(s, tg.k)) Object.assign(s, WaveSteps.set(s, tg.k, WaveSteps.fromPos(tg.k, v)))
    }
    else s[tg.k] = v
    return { label: kn.label, value: kn.text(SynthRows.mapped(s)) }
}

// The signs the keyboard's font lacks (a49_display.rs), in letters it has: − as -, ± as +-, → as >
function plain(text) {
    return text.replace(/\u2212/g, "-").replace(/\u00b1/g, "+-").replace(/\u2192/g, ">")
}

// Knob n's line: "3 Cutoff" on the left, its value on the right, cut to fit
function line(n, label, value) {
    const left = (n + 1) + " " + label
    const room = CHARS - value.length - 1
    const l = left.length > room ? left.slice(0, Math.max(0, room)) : left
    return (l + " ".repeat(Math.max(1, CHARS - l.length - value.length)) + value).slice(0, CHARS)
}

// A bar the display's width filled to v (0–1), in eighths of a letter
function bar(v) {
    const eighths = Math.round(Math.max(0, Math.min(1, v)) * CHARS * 8)
    const full = Math.floor(eighths / 8), part = eighths % 8
    let s = "█".repeat(full)
    if (part) s += String.fromCharCode(0x2588 + 8 - part)
    return s + "░".repeat(CHARS - s.length)
}
