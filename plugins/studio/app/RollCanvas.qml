import QtQuick

// What the roll shows, painted: the rows (black keys and keys outside the scale darker), the grid, the loop, the other
// tracks' notes faintly, the linked copies' regions (#5323) and this track's notes on top, a copy's dimmed. It is only as big as the view and paints the part scrolled to
// (viewX, viewY), so a long song costs no more than a short one.
Canvas {
    id: cv
    required property QtObject c
    property var rows: []
    property real rowH: 16
    property real ppb: 40               // pixels per beat
    property real beats: 32
    property int beatsPerBar: 4
    property real grid: 0.25
    property var notes: []
    property var ghosts: []             // the other tracks' notes, [{ notes, color }…], drawn faintly behind in their colours
    property int active: -1             // the note being drawn or moved, lit
    property var selected: []           // the selected notes' indices (select.js): lit and outlined
    property real loopStart: 0
    property real loopEnd: 0
    property real viewX: 0
    property real viewY: 0
    property bool drums: false
    property color noteColor: c.primary
    property var regions: []            // linked copies' spans (regions.js spans), tinted in their pattern's colour
    property var colorOf: null          // a pattern's colour (RollRegions)
    property var bandOf: null           // a region's rows, { y, h } (RollRegions): only they are tinted
    readonly property real ghostAlpha: 0.08

    renderStrategy: Canvas.Cooperative
    onRowsChanged: requestPaint()
    onNotesChanged: requestPaint()
    onGhostsChanged: requestPaint()
    onRegionsChanged: requestPaint()
    onNoteColorChanged: requestPaint()
    onActiveChanged: requestPaint()
    onSelectedChanged: requestPaint()
    onPpbChanged: requestPaint()
    onViewXChanged: requestPaint()
    onViewYChanged: requestPaint()
    onGridChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onLoopStartChanged: requestPaint()
    onLoopEndChanged: requestPaint()

    function rowOf(key) {
        for (let i = 0; i < rows.length; i++) if (rows[i].key === key) return i
        return -1
    }

    function shade(col, a) { return Qt.rgba(col.r, col.g, col.b, a) }

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const w = width, h = height
        ctx.translate(-viewX, -viewY)
        const x0 = viewX, x1 = viewX + w, y0 = viewY, y1 = viewY + h
        const songW = beats * ppb

        // Rows
        const r0 = Math.max(0, Math.floor(y0 / rowH)), r1 = Math.min(rows.length - 1, Math.ceil(y1 / rowH))
        for (let i = r0; i <= r1; i++) {
            const row = rows[i]
            let a = drums ? (i % 2 ? 0.03 : 0.0) : row.black ? 0.0 : 0.035
            if (!row.inScale) a = -1
            ctx.fillStyle = a < 0 ? "rgba(0,0,0,0.25)" : shade(c.text, a)
            ctx.fillRect(x0, i * rowH, w, rowH)
            if (row.root && !drums) {
                ctx.fillStyle = shade(c.primary, 0.07)
                ctx.fillRect(x0, i * rowH, w, rowH)
            }
            ctx.fillStyle = shade(c.text, 0.05)
            ctx.fillRect(x0, (i + 1) * rowH - 1, w, 1)
        }

        // Past the song's end: dimmed
        if (songW < x1) {
            ctx.fillStyle = "rgba(0,0,0,0.35)"
            ctx.fillRect(songW, y0, x1 - songW, h)
        }

        // Loop
        if (loopEnd > loopStart) {
            ctx.fillStyle = shade(c.accent, 0.05)
            ctx.fillRect(loopStart * ppb, y0, (loopEnd - loopStart) * ppb, h)
        }

        // Grid: the snap steps faint, beats stronger, bars strongest
        const step = grid * ppb >= 6 ? grid : (ppb >= 12 ? 1 : beatsPerBar)
        const first = Math.floor(x0 / ppb / step) * step
        for (let b = first; b * ppb <= x1; b += step) {
            const bar = Math.abs(b / beatsPerBar - Math.round(b / beatsPerBar)) < 1e-6
            const beat = Math.abs(b - Math.round(b)) < 1e-6
            ctx.fillStyle = shade(c.text, bar ? 0.22 : beat ? 0.1 : 0.04)
            ctx.fillRect(Math.round(b * ppb), y0, 1, h)
        }

        // Linked copies: each region's span tinted in its pattern's colour over its own rows, edged on both sides (the
        // source more)
        const copies = {}
        for (const g of regions) {
            const gx = g.start * ppb, gw = g.len * ppb
            if (!g.source) copies[g.id] = true
            if (gx > x1 || gx + gw < x0 || !colorOf) continue
            const col = colorOf(g.pattern)
            const band = bandOf ? bandOf(g) : null
            const by = band ? band.y : y0, bh = band ? band.h : h
            ctx.fillStyle = shade(col, g.source ? 0.12 : 0.08)
            ctx.fillRect(gx, by, gw, bh)
            ctx.fillStyle = shade(col, g.source ? 0.7 : 0.45)
            ctx.fillRect(gx, by, g.source ? 2 : 1, bh)
            ctx.fillRect(gx + gw - 1, by, 1, bh)
            if (band) { ctx.fillRect(gx, by, gw, 1); ctx.fillRect(gx, by + bh - 1, gw, 1) }
        }

        // The other tracks' notes, filled faintly in their own colours: which track a note behind is can be told
        for (const g of ghosts) {
            ctx.fillStyle = shade(g.color, ghostAlpha)
            for (const n of g.notes) {
                const r = rowOf(n.key)
                if (r < 0 || n.t * ppb > x1 || (n.t + n.len) * ppb < x0 || r * rowH > y1 || (r + 1) * rowH < y0) continue
                const nw = Math.max(3, n.len * ppb - 1), rad = Math.min(4, nw / 2, (rowH - 2) / 2)
                ctx.beginPath()
                ctx.roundedRect(n.t * ppb, r * rowH + 1, nw, rowH - 2, rad, rad)
                ctx.fill()
            }
        }

        // This track's notes: brighter the harder they're played; the selected ones in the accent, outlined, so they
        // stand apart from the rest however hard any is played
        const picked = {}
        for (const i of selected) picked[i] = true
        for (let i = 0; i < notes.length; i++) {
            const n = notes[i]
            const r = rowOf(n.key)
            if (r < 0) continue
            const x = n.t * ppb, nw = Math.max(3, n.len * ppb - 1), y = r * rowH + 1
            if (x > x1 || x + nw < x0 || y > y1 || y + rowH < y0) continue
            const vel = (n.vel === undefined ? 100 : n.vel) / 127
            const on = picked[i] === true
            // A linked copy's notes a little dimmer than the source's, which are the ones it plays
            const dim = n.r && copies[n.r] ? 0.7 : 1
            ctx.fillStyle = i === active || on ? c.accent : shade(noteColor, (0.45 + 0.55 * vel) * dim)
            const rad = Math.min(4, nw / 2, (rowH - 2) / 2)
            ctx.beginPath()
            ctx.roundedRect(x, y, nw, rowH - 2, rad, rad)
            ctx.fill()
            if (on) {
                ctx.strokeStyle = c.title
                ctx.lineWidth = 1.5
                ctx.beginPath()
                ctx.roundedRect(x + 0.75, y + 0.75, nw - 1.5, rowH - 3.5, rad, rad)
                ctx.stroke()
            }
            // The grip at the right end: drag it for a longer or shorter note
            if (!drums && nw > 14) {
                ctx.fillStyle = "rgba(0,0,0,0.25)"
                ctx.fillRect(x + nw - 4, y + 3, 2, rowH - 8)
            }
        }
    }
}
