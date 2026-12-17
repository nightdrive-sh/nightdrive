import QtQuick
import "clips.js" as Clips

// An audio track's clips, painted (#5318): the grid as the roll's, and each clip a block in the track's colour with its
// waveform (the loudest sample of each pixel's stretch, mirrored round the middle), its file's name at its top. As the
// roll's canvas it is only as big as the view and paints the part scrolled to, so a long take costs no more than a
// short one. A clip whose waveform hasn't come yet is drawn without it. Behind them the other tracks' notes, faint in
// their own colours as the roll draws them, high notes high: a take can be lined up with the song around it.
// A clip's waveform is drawn at its own gain (#5319), the part pushed past full level in the warning colour, and its
// gain's handle (chipAt) sits at its top right while the pointer is on it, while it is picked, or once it isn't 0 dB.
Canvas {
    id: cv
    required property QtObject c
    required property QtObject takes
    property var clips: []
    property real tempo: 110
    property real ppb: 40
    property real beats: 32
    property int beatsPerBar: 4
    property real grid: 0.25
    property real loopStart: 0
    property real loopEnd: 0
    property real viewX: 0
    property int selected: -1
    property int hovered: -1                // the clip under the pointer
    property bool chipHot: false            // the pointer on its gain handle, or dragging it
    property color tint: c.primary
    property var ghosts: []             // the other tracks' notes, [{ notes, color }…] (Studio.qml, as the roll's)
    // The take being recorded, drawn growing from where it began to the playhead (-1: none)
    property real liveFrom: -1
    property real liveTo: -1

    renderStrategy: Canvas.Cooperative
    onClipsChanged: requestPaint()
    onPpbChanged: requestPaint()
    onViewXChanged: requestPaint()
    onSelectedChanged: requestPaint()
    onHoveredChanged: requestPaint()
    onChipHotChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onGridChanged: requestPaint()
    onLoopStartChanged: requestPaint()
    onLoopEndChanged: requestPaint()
    onTintChanged: requestPaint()
    onLiveToChanged: requestPaint()
    onTempoChanged: requestPaint()
    onGhostsChanged: requestPaint()
    Connections { target: cv.takes; function onWavesRevChanged() { cv.requestPaint() } }

    function shade(col, a) { return Qt.rgba(col.r, col.g, col.b, a) }
    readonly property real pad: 10
    readonly property int chipW: 62
    readonly property int chipH: 20

    // Clip i's gain handle in the canvas's content coordinates (viewX not taken off), or null where it isn't shown: a
    // clip too short for it, or neither pointed at, picked nor changed. AudioLane asks it where a press lands.
    function chip(i) {
        const cl = clips[i]
        if (!cl) return null
        const x = cl.start * ppb, cw = Math.max(2, cl.len * Clips.bps(tempo) * ppb)
        if (cw < chipW + 24) return null
        if (i !== hovered && i !== selected && Clips.gainOf(cl) === 0) return null
        return { x: x + cw - 1 - 5 - chipW, y: pad + 5, w: chipW, h: chipH }
    }
    function chipAt(px, py) {
        for (let i = clips.length - 1; i >= 0; i--) {
            const r = chip(i)
            if (r && px >= r.x && px < r.x + r.w && py >= r.y && py < r.y + r.h) return i
        }
        return -1
    }

    // The other tracks' notes across the lane's height, from their lowest key at the bottom to their highest at the top
    // (the lane has no rows of its own), each a line as thick as a key's share of it, at most a roll row's.
    readonly property real ghostAlpha: 0.1
    function paintGhosts(ctx, x0, x1, top, bh) {
        let lo = 128, hi = -1
        for (const g of ghosts) for (const n of g.notes) { lo = Math.min(lo, n.key); hi = Math.max(hi, n.key) }
        if (hi < 0) return
        const span = hi - lo + 1
        const kh = Math.max(2, Math.min(12, bh / span))
        const y0 = top + (bh - kh * span) / 2       // a few keys sit in the middle, not spread over the whole lane
        for (const g of ghosts) {
            ctx.fillStyle = shade(g.color, ghostAlpha)
            for (const n of g.notes) {
                const x = n.t * ppb, nw = Math.max(3, n.len * ppb - 1)
                if (x > x1 || x + nw < x0) continue
                const y = y0 + (hi - n.key) * kh, nh = Math.max(1.5, kh - 1), rad = Math.min(3, nw / 2, nh / 2)
                ctx.beginPath()
                ctx.roundedRect(x, y, nw, nh, rad, rad)
                ctx.fill()
            }
        }
    }

    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        const w = width, h = height
        ctx.translate(-viewX, 0)
        const x0 = viewX, x1 = viewX + w
        const songW = beats * ppb

        if (songW < x1) {
            ctx.fillStyle = "rgba(0,0,0,0.35)"
            ctx.fillRect(songW, 0, x1 - songW, h)
        }
        if (loopEnd > loopStart) {
            ctx.fillStyle = shade(c.accent, 0.05)
            ctx.fillRect(loopStart * ppb, 0, (loopEnd - loopStart) * ppb, h)
        }
        const step = grid * ppb >= 6 ? grid : (ppb >= 12 ? 1 : beatsPerBar)
        for (let b = Math.floor(x0 / ppb / step) * step; b * ppb <= x1; b += step) {
            const bar = Math.abs(b / beatsPerBar - Math.round(b / beatsPerBar)) < 1e-6
            const beat = Math.abs(b - Math.round(b)) < 1e-6
            ctx.fillStyle = shade(c.text, bar ? 0.22 : beat ? 0.1 : 0.04)
            ctx.fillRect(Math.round(b * ppb), 0, 1, h)
        }

        const top = pad, bh = h - 2 * pad, mid = top + bh / 2
        paintGhosts(ctx, x0, x1, top, bh)
        const k = Clips.bps(tempo)
        for (let i = 0; i < clips.length; i++) {
            const cl = clips[i]
            const x = cl.start * ppb, cw = Math.max(2, cl.len * k * ppb)
            if (x > x1 || x + cw < x0) continue
            const on = i === selected
            ctx.fillStyle = shade(tint, on ? 0.3 : 0.17)
            ctx.beginPath()
            ctx.roundedRect(x, top, cw - 1, bh, 6, 6)
            ctx.fill()
            ctx.strokeStyle = on ? c.title : shade(tint, 0.55)
            ctx.lineWidth = on ? 1.5 : 1
            ctx.stroke()
            // The waveform, over the part in view
            const wave = takes.wave(cl.file)
            const g = Clips.factor(Clips.gainOf(cl))
            if (wave && wave.peaks && wave.peaks.length) {
                const ink = shade(tint, on ? 0.95 : 0.8), over = c.warning
                const from = Math.max(x, x0), to = Math.min(x + cw - 1, x1)
                const secsPerPx = 1 / (ppb * k)
                for (let px = Math.floor(from); px < to; px++) {
                    const t0 = cl.offset + (px - x) * secsPerPx
                    const i0 = Math.floor(t0 / wave.every), i1 = Math.max(i0 + 1, Math.ceil((t0 + secsPerPx) / wave.every))
                    let p = 0
                    for (let j = Math.max(0, i0); j < Math.min(i1, wave.peaks.length); j++) p = Math.max(p, wave.peaks[j])
                    // At the clip's gain, on a square-root curve: a quiet take still shows its shape, and a note's fade
                    // still looks like one. Past full level it is cut at the lane's height, in the warning colour.
                    const lv = p * g
                    const half = Math.max(0.5, Math.sqrt(Math.min(1, lv)) * (bh / 2 - 6))
                    ctx.fillStyle = lv > 1 ? over : ink
                    ctx.fillRect(px, mid - half, 1, 2 * half)
                }
            }
            if (cw > 40) {
                // Inside its clip only: a short piece's name doesn't run over the next
                ctx.save()
                ctx.beginPath()
                ctx.rect(x, top, cw - 8, bh)
                ctx.clip()
                ctx.fillStyle = on ? c.title : c.dim
                ctx.font = "10px \"" + c.font + "\""
                const name = cl.file.replace(/^.*\//, "").replace(/\.wav$/i, "")
                ctx.fillText(name, Math.max(x, x0) + 7, top + 14)
                ctx.restore()
            }
            const r = chip(i)
            if (r) {
                const hot = chipHot && (i === hovered || i === selected)
                const db = Clips.gainOf(cl)
                ctx.fillStyle = hot ? c.title : shade(c.solid, 0.85)
                ctx.beginPath()
                ctx.roundedRect(r.x, r.y, r.w, r.h, r.h / 2, r.h / 2)
                ctx.fill()
                ctx.fillStyle = hot ? c.solid : db === 0 ? c.dim : db > 0 ? c.warning : c.title
                ctx.font = "10px \"" + c.font + "\""
                ctx.textAlign = "center"
                ctx.fillText(Clips.gainText(db), r.x + r.w / 2, r.y + 14)
                ctx.textAlign = "start"
            }
        }

        // The take being recorded
        if (liveFrom >= 0 && liveTo > liveFrom) {
            const x = liveFrom * ppb, lw = (liveTo - liveFrom) * ppb
            ctx.fillStyle = shade(c.danger, 0.18)
            ctx.strokeStyle = shade(c.danger, 0.7)
            ctx.lineWidth = 1
            ctx.beginPath()
            ctx.roundedRect(x, top, lw, bh, 6, 6)
            ctx.fill()
            ctx.stroke()
        }
    }
}
