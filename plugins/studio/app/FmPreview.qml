import QtQuick

// A picture of the FM synth's sound, as SoundPreview is the synth's: one note held a while and let go, its wave slowed
// down. The outline is the envelope (Shape and Length: a strike's long fall, an organ's hold, brass's swell); the wave
// thickens with Tone and as the modulation's own envelope opens, Bell bends it out of repeating, Bite spikes its start,
// Width doubles it and Motion makes it waver. Worked out from the same numbers as engine/src/fm_map.rs.
Canvas {
    id: cv
    required property QtObject c
    property var fm: null
    property real seconds: 3.0             // the time the picture spans
    property real hold: 1.2                // how long the note is held before it is let go
    property int cycles: 30                // waves drawn across it: far fewer than real, so their shape shows

    renderStrategy: Canvas.Cooperative
    onFmChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    function clamp(v) { return Math.max(0, Math.min(1, v)) }
    function lerp(a, b, t) { return a + (b - a) * t }

    // The amplitude's and the modulation's envelopes, as fm_map.rs makes them
    function envelopes(s) {
        const shape = clamp(s.shape), m = Math.pow(2, (clamp(s.length) - 0.5) * 5), bell = clamp(s.bell)
        const ring = 1 + 5 * bell * bell
        if (shape <= 0.5) {
            const u = shape * 2, a = 0.001 + 0.006 * u, d = (0.35 + 2.2 * (1 - u)) * m, su = Math.pow(u, 1.5)
            const r = (0.12 + 0.2 * u) * m * ring
            return { amp: { a: a, d: d, s: su, r: r }, mod: { a: a, d: d * lerp(0.3, 1, u), s: su, r: r } }
        }
        const u = (shape - 0.5) * 2, a = 0.007 + 0.9 * u * u * Math.sqrt(m), r = (0.32 + 1.6 * u) * m
        return { amp: { a: a, d: 0.6 * m, s: 1 - 0.2 * u, r: r },
                 mod: { a: a * (1 + 0.8 * u) + 0.02 * u, d: 0.6 * m, s: 0.85 - 0.25 * u, r: r } }
    }
    function level(e, t) {
        const held = tt => tt < e.a ? tt / e.a : e.s + (1 - e.s) * Math.exp(-6.9 * (tt - e.a) / e.d)
        if (t < hold) return held(t)
        return held(hold) * Math.exp(-6.9 * (t - hold) / e.r)
    }

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const s = fm
        if (!s) return
        const w = width, h = height, mid = h / 2, amp = h * 0.42
        const e = envelopes(s)
        const tone = clamp(s.tone), bell = clamp(s.bell), bite = clamp(s.bite), motion = clamp(s.motion)
        const m = Math.pow(2, (clamp(s.length) - 0.5) * 5)
        const index = 0.15 + 6 * Math.pow(tone, 1.5), ratio = 1 + 3 * Math.pow(bell, 1.4)
        const hammer = 3 * bite * bite, tineDecay = (0.06 + 0.25 * (1 - bite)) * Math.pow(m, 0.3)
        const n = Math.max(2, Math.floor(w * 2))
        // The let-go moment
        ctx.fillStyle = Qt.rgba(c.text.r, c.text.g, c.text.b, 0.12)
        ctx.fillRect(hold / seconds * w, 4, 1, h - 8)

        const draw = (detune, alpha) => {
            ctx.strokeStyle = Qt.rgba(c.accent.r, c.accent.g, c.accent.b, alpha)
            ctx.lineWidth = 1.2
            ctx.beginPath()
            for (let i = 0; i < n; i++) {
                const t = i / n * seconds
                const ph = t / seconds * cycles * detune
                const tine = Math.exp(-6.9 * t / tineDecay)
                const I = index * level(e.mod, t) + hammer * tine
                const y0 = Math.sin(2 * Math.PI * ph + I * Math.sin(2 * Math.PI * ph * ratio))
                const wob = 1 - motion * 0.3 * (1 + Math.sin(t * (3.5 + motion * 3) * 2 * Math.PI))
                const x = i / 2, y = mid - y0 * level(e.amp, t) * amp * wob
                if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y)
            }
            ctx.stroke()
        }
        if (clamp(s.width) > 0.1) draw(1 + clamp(s.width) * 0.02, 0.35)
        draw(1, 0.95)

        // The envelope's outline
        ctx.strokeStyle = Qt.rgba(c.title.r, c.title.g, c.title.b, 0.35)
        ctx.lineWidth = 1
        ctx.beginPath()
        for (let i = 0; i < w; i += 2) {
            const y = mid - level(e.amp, i / w * seconds) * amp
            if (i === 0) ctx.moveTo(i, y); else ctx.lineTo(i, y)
        }
        ctx.stroke()
    }
}
