// Copied from plugins/studio/app/curvehandles.js on 23.12.2026 (a QML library a page can't load), as Handles here: not kept in step.
"use strict";
const Handles = (() => {
// The points on the synth page's curve that the mouse drags (#5370, CurveHandles.qml): where each one stands on the
// picked tile's curve, and which knobs it turns when moved. A point moves the way its knobs do: across is a time, up and
// down a level. They stand on the curve without its wobble (tremolo, wah, vibrato), which stays the knobs' alone: a point
// that shook with it couldn't be followed by hand. Tone and Width have no curve over the note, and so no points.
//
// Everything over time falls as exp(-6.9 t / T), so it never ends at a place to take hold of: a fall's point is a third
// of the way along it, where nine tenths of it is done, the corner the eye sees.

var KNEE = 1 / 3
var LEFT = Math.exp(-6.9 * KNEE)            // what is left of a fall at its point
var BRIGHT_OCT = 8.3                        // the picture's height in octaves (scope.js)
// A fall slower than the key is held has its corner after it: its point stays on the held part, this far along it
var HELD = 0.85
// The last point of the picture still easy to take hold of
var END = 0.985
// A knob may stand past what the picture has room for (a tail of 12 s): its point waits at the edge. Dragged back in it
// takes up what is over within this much of the picture's width or height, then follows the pointer: no jump in the
// sound, and no long drag with the point standing still
var TAKE_UP = { t: 0.04, v: 0.15 }

// Each curve's points, left to right: x and y are the knobs its two ways turn
var POINTS = {
    loud: [{ id: "rise", x: "ampRise" }, { id: "fall", x: "ampFall" }, { id: "hold", y: "ampHold" }, { id: "tail", x: "ampTail" }],
    bright: [{ id: "peak", x: "cutRise", y: "cutPeak" }, { id: "fall", x: "cutFall" }, { id: "rest", y: "cutRest" }],
    pitch: [{ id: "bend", y: "pitchBend" }, { id: "slide", x: "pitchSlide" }]
}
function points(id) { return POINTS[id] || [] }

function fallen(t, secs) { return Math.exp(-6.9 * t / Math.max(secs, 1e-4)) }
// Rising for `rise`, then falling for `fall` to `rest`, while the key is held
function held(t, rise, fall, rest) {
    return t < rise ? t / Math.max(rise, 1e-4) : rest + (1 - rest) * fallen(t - rise, fall)
}
function kneeAt(rise, fall, hold) { return Math.min(rise + fall * KNEE, rise + (hold - rise) * HELD) }
// Pitch is drawn on a square-root scale (synthrows.js lane)
function pitchY(st) { return 0.5 + 0.5 * Math.sign(st) * Math.sqrt(Math.min(1, Math.abs(st) / Rows.BEND_SEMI)) }

// Where point `p` of curve `id` stands for the mapped sound m: t in seconds, v 0–1 of the picture's height; null when it
// would change nothing heard; overT and overV: how far past there its knobs really are, when it waits at an edge (no fall to time, the key let go before the rise is over)
function at(id, p, m, total, hold) {
    const end = total * END
    if (id === "loud") {
        const env = t => held(t, m.attack, m.decay, m.sustain)
        if (p === "rise") { const t = Math.min(m.attack, hold); return { t: t, v: Math.min(1, t / Math.max(m.attack, 1e-4)), overT: m.attack - t } }
        if (p === "tail") {
            const t = Math.min(hold + m.release * KNEE, end)
            return { t: t, v: env(hold) * fallen(t - hold, m.release), overT: hold + m.release * KNEE - t }
        }
        if (m.attack >= hold) return null
        if (p === "hold") return { t: hold, v: env(hold) }
        if (m.sustain > 0.98) return null
        const t = kneeAt(m.attack, m.decay, hold)
        return { t: t, v: env(t), overT: m.attack + m.decay * KNEE - t }
    }
    if (id === "bright") {
        const rest = Rows.cutoffKnob(m.cutoff), oct = m.fenvOct / BRIGHT_OCT
        const env = t => t < hold ? held(t, m.fenvAttack, m.fenvDecay, 0)
                                  : held(hold, m.fenvAttack, m.fenvDecay, 0) * fallen(t - hold, m.fenvDecay)
        const on = (t, e, real) => {
            const v = rest + e * oct
            return { t: t, v: Rows.clamp(v), overT: real - t, overV: v - Rows.clamp(v) }
        }
        if (p === "peak") { const t = Math.min(m.fenvAttack, hold); return on(t, Math.min(1, t / Math.max(m.fenvAttack, 1e-4)), m.fenvAttack) }
        if (p === "rest") return on(end, env(end), end)
        if (m.fenvOct < 0.05 || m.fenvAttack >= hold) return null
        const t = kneeAt(m.fenvAttack, m.fenvDecay, hold)
        return on(t, env(t), m.fenvAttack + m.fenvDecay * KNEE)
    }
    if (id === "pitch") {
        if (p === "bend") return { t: 0, v: pitchY(m.bend) }
        if (Math.abs(m.bend) < 0.05) return null
        const t = m.bendTime * KNEE
        return { t: t, v: pitchY(m.bend * LEFT) }
    }
    return null
}

// A drag of d where the knob is `over` past the point: back in (d < 0), what is over goes first, within `room`
function takenUp(d, over, room) {
    if (d >= 0 || over <= 0) return d
    const s = Math.min(room, over)
    return d > -s ? d * over / s : d + s - over
}

// Point p moved from where it stood with sound m by dt seconds and dv of the height: its knobs' new places (0–1). A way
// not moved (null) leaves its knob out, so a drag straight up doesn't touch the time.
function moved(id, p, m, dt, dv, total, hold) {
    const a = at(id, p, m, total, hold) || {}
    if (dt !== null) dt = takenUp(dt, a.overT || 0, TAKE_UP.t * total)
    if (dv !== null) dv = takenUp(dv, a.overV || 0, TAKE_UP.v)
    const o = {}, lvl = Rows.clamp
    if (id === "loud") {
        if (p === "rise" && dt !== null) o.ampRise = Rows.RISE.knob(m.attack + dt)
        if (p === "fall" && dt !== null) o.ampFall = Rows.FALL.knob(m.decay + dt / KNEE)
        if (p === "tail" && dt !== null) o.ampTail = Rows.FALL.knob(m.release + dt / KNEE)
        // Where the key goes up some of the fall may be left over the hold: the point follows the pointer all the same
        if (p === "hold" && dv !== null) o.ampHold = lvl(m.sustain + dv / Math.max(0.1, 1 - fallen(hold - m.attack, m.decay)))
    } else if (id === "bright") {
        if (p === "peak" && dt !== null) o.cutRise = Rows.RISE.knob(m.fenvAttack + dt)
        if (p === "peak" && dv !== null) o.cutPeak = lvl((m.fenvOct + dv * BRIGHT_OCT * Math.max(1, m.fenvAttack / hold)) / Rows.PEAK_OCT)
        if (p === "fall" && dt !== null) o.cutFall = Rows.FALL.knob(m.fenvDecay + dt / KNEE)
        if (p === "rest" && dv !== null) o.cutRest = lvl(Rows.cutoffKnob(m.cutoff) + dv)
    } else if (id === "pitch") {
        if (p === "bend" && dv !== null) {
            const u = Math.max(-1, Math.min(1, (pitchY(m.bend) + dv - 0.5) * 2))
            o.pitchBend = lvl(Math.sign(u) * u * u / 2 + 0.5)
        }
        if (p === "slide" && dt !== null) o.pitchSlide = Rows.SLIDE.knob(m.bendTime + dt / KNEE)
    }
    return o
}

// What a point's knobs say now, as their tile does: "Rise 5 ms · Peak +2.7 oct"
function words(id, point, m) {
    const row = Rows.ROWS.find(r => r.id === id)
    if (!row || !point) return ""
    return [point.x, point.y].filter(k => k).map(k => {
        const kn = row.knobs.find(n => n.k === k)
        return kn.label + " " + kn.text(m)
    }).join(" · ")
}
return { KNEE, LEFT, BRIGHT_OCT, HELD, END, TAKE_UP, POINTS, points, fallen, held, kneeAt, pitchY, at, takenUp, moved, words };
})();
