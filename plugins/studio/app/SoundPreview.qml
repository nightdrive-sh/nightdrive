import QtQuick

// A picture of the synth's sound: one note held a while and let go, drawn as its wave would look on a scope, slowed
// down. The outline is the envelope (Shape and Length: a pluck's spike, a pad's swell), the wave's own shape follows
// Wave and Bright (and Bite's snap at the start), Width doubles it, Motion makes it waver. It is worked out from the
// same numbers as the engine's synth_map.rs, so what it shows is what plays.
Canvas {
    id: cv
    required property QtObject c
    property var synth: null
    property real seconds: 3.0             // the time the picture spans
    property real hold: 1.2                // how long the note is held before it is let go
    property int cycles: 46                // waves drawn across it: far fewer than real, so their shape shows

    renderStrategy: Canvas.Cooperative
    onSynthChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    function clamp(v) { return Math.max(0, Math.min(1, v)) }

    // The envelope, as synth_map.rs makes it
    function envelope(s) {
        const shape = clamp(s.shape), m = Math.pow(2, (clamp(s.length) - 0.5) * 5)
        if (shape <= 0.5) {
            const u = shape * 2
            return { a: 0.002 + 0.008 * u, d: (0.25 + 0.6 * (1 - u)) * m, s: Math.pow(u, 1.5), r: (0.06 + 0.25 * u) * m }
        }
        const u = (shape - 0.5) * 2
        return { a: 0.005 + 1.2 * u * u * Math.sqrt(m), d: 0.5 * m, s: 1 - 0.25 * u, r: (0.3 + 1.7 * u) * m }
    }
    function level(e, t) {
        if (t < hold) {
            if (t < e.a) return t / e.a
            const td = t - e.a
            return e.s + (1 - e.s) * Math.exp(-6.9 * td / e.d)
        }
        return level(e, Math.min(hold - 1e-4, hold)) * Math.exp(-6.9 * (t - hold) / e.r)
    }
    function wave(w, ph) {
        const x = clamp(w) * 3, i = Math.min(2, Math.floor(x)), f = x - i
        const shape = n => n === 0 ? Math.sin(ph * 2 * Math.PI)
                         : n === 1 ? 1 - 4 * Math.abs(ph - 0.5)
                         : n === 2 ? 2 * ph - 1
                         : (ph < 0.5 ? 1 : -1)
        return shape(i) * (1 - f) + shape(i + 1) * f
    }

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const s = synth
        if (!s) return
        const w = width, h = height, mid = h / 2, amp = h * 0.42
        const e = envelope(s)
        const bright = clamp(s.bright), bite = clamp(s.bite), motion = clamp(s.motion), width_ = clamp(s.width)
        const n = Math.max(2, Math.floor(w))
        // The let-go moment
        ctx.fillStyle = Qt.rgba(c.text.r, c.text.g, c.text.b, 0.12)
        ctx.fillRect(hold / seconds * w, 4, 1, h - 8)

        const draw = (detune, alpha) => {
            ctx.strokeStyle = Qt.rgba(c.accent.r, c.accent.g, c.accent.b, alpha)
            ctx.lineWidth = 1.3
            ctx.beginPath()
            for (let i = 0; i < n; i++) {
                const t = i / n * seconds
                const ph = (t / seconds * cycles * detune) % 1
                const fenv = Math.exp(-6.9 * t / (0.08 + 0.52 * clamp(s.length)))
                // Dark smooths the wave towards a sine; Bite opens it at the start
                const open = clamp(bright * 0.85 + bite * 0.6 * fenv + 0.1)
                const sh = wave(s.wave, ph) * open + Math.sin(ph * 2 * Math.PI) * (1 - open)
                const wob = 1 + 0.15 * motion * Math.sin(t * (0.4 + motion * 5.5) * 2 * Math.PI)
                const y = mid - sh * level(e, t) * amp * wob
                if (i === 0) ctx.moveTo(i, y); else ctx.lineTo(i, y)
            }
            ctx.stroke()
        }
        if (width_ > 0.1) draw(1 + width_ * 0.03, 0.35)
        draw(1, 0.95)

        // The envelope's outline
        ctx.strokeStyle = Qt.rgba(c.title.r, c.title.g, c.title.b, 0.35)
        ctx.lineWidth = 1
        ctx.beginPath()
        for (let i = 0; i < n; i += 2) {
            const y = mid - level(e, i / n * seconds) * amp
            if (i === 0) ctx.moveTo(i, y); else ctx.lineTo(i, y)
        }
        ctx.stroke()
    }
}
