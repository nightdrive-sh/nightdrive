import QtQuick
import "synthrows.js" as Rows

// One row of the synth's page (#5364) drawn over a single note's life, left to right from the key going down past it
// going up (`hold`) to its tail: how loud, how bright, its pitch, its wave or its width at each moment, worked out as
// the engine plays it (synthrows.js lane). The picked row's line is thicker and filled brighter. With `scope` it is the
// sound itself instead, the top row: its wave (Tone) inside its loudness, a bright sound's edges sharper.
Canvas {
    id: ln
    required property QtObject c
    property var m: null                    // the mapped setting (synthrows.js mapped)
    property string row: "loud"
    property color colour: c.primary
    property bool picked: false
    property bool scope: false
    property real total: 4.0                // the seconds drawn
    property real hold: 2.0                 // the key let go here
    renderStrategy: Canvas.Cooperative
    onMChanged: requestPaint()
    onPickedChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    function rgba(col, a) { return Qt.rgba(col.r, col.g, col.b, a) }
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        if (!m || width < 4) return
        const W = width, H = height, top = 4, bot = H - 4
        const X = t => t / total * W, Y = v => bot - v * (bot - top)
        // The key going down and up, on every row in the same place
        ctx.strokeStyle = rgba(c.text, 0.22); ctx.lineWidth = 1
        for (const t of [0, hold]) { ctx.beginPath(); ctx.moveTo(Math.round(X(t)) + 0.5, 0); ctx.lineTo(Math.round(X(t)) + 0.5, H); ctx.stroke() }
        const n = Math.max(60, Math.round(W / 2))
        if (scope) {
            // Far fewer cycles than real, so the wave's shape shows
            const cycles = Math.max(20, Math.round(W / 9))
            ctx.beginPath()
            for (let i = 0; i <= n * 3; i++) {
                const t = i / (n * 3) * total
                const a = Rows.lane("loud", m, t, hold)
                const w = Rows.lane("tone", m, t, hold) * 3, ph = (t / total * cycles) % 1
                const shapes = [Math.sin(2 * Math.PI * ph), 1 - 4 * Math.abs(ph - 0.5), 1 - 2 * ph, ph < 0.5 ? 1 : -1]
                const k = Math.min(2, Math.floor(w)), f = w - k
                const y = H / 2 - (shapes[k] * (1 - f) + shapes[k + 1] * f) * a * (H / 2 - 3)
                if (i === 0) ctx.moveTo(X(t), y); else ctx.lineTo(X(t), y)
            }
            ctx.strokeStyle = rgba(c.primary, 0.7); ctx.lineWidth = 1; ctx.stroke()
            return
        }
        if (row === "pitch") {
            // The note's own pitch: the line it bends and wobbles round
            ctx.strokeStyle = rgba(c.text, 0.12)
            ctx.beginPath(); ctx.moveTo(0, Y(0.5)); ctx.lineTo(W, Y(0.5)); ctx.stroke()
        }
        ctx.beginPath()
        for (let i = 0; i <= n; i++) {
            const t = i / n * total, y = Y(Rows.lane(row, m, t, hold))
            if (i === 0) ctx.moveTo(0, y); else ctx.lineTo(X(t), y)
        }
        ctx.strokeStyle = colour; ctx.lineWidth = picked ? 2.2 : 1.6; ctx.stroke()
        if (row !== "pitch") {
            ctx.lineTo(W, bot); ctx.lineTo(0, bot); ctx.closePath()
            ctx.fillStyle = rgba(colour, picked ? 0.2 : 0.1); ctx.fill()
        }
    }
}
