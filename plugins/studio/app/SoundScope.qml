import QtQuick
import "scope.js" as Scope

// The synth page's picture of the sound (#5364): one note's life left to right, from the key going down past it going
// up (`hold`) to its tail, its wave (Tone) inside its loudness, worked out as the engine plays it (synthrows.js lane).
// Over it the picked tile's own curve when it has one that changes over the note (Loudness, Brightness, Pitch), so a
// knob turned there shows what it does; Tone and Width are already in the wave, or are no line over time.
// Two layers, each drawn again only when what it reads changes (scope.js, #5376): a knob's turn redraws its own tile's
// curve every frame, and the wave only when it changes the wave too.
Item {
    id: sc
    required property QtObject c
    property var m: null                    // the mapped setting (synthrows.js mapped)
    property string overlay: ""             // the picked tile's id: loud, bright or pitch draw their curve over it
    property color colour: c.primary
    property real total: 4.0                // the seconds drawn
    property real hold: 2.0                 // the key let go here
    readonly property bool curve: Scope.hasCurve(overlay)

    function rgba(col, a) { return Qt.rgba(col.r, col.g, col.b, a) }

    // The keys up and down, and the wave inside its loudness
    Canvas {
        id: waveLayer
        objectName: "scopeWave"
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        // What the wave reads, and how it is drawn (the theme's colours too): a change of anything else leaves it as it is
        readonly property string key: sc.m ? Scope.waveKey(sc.m) + sc.curve + [width, height, sc.total, sc.hold,
                                                                                 sc.c.primary, sc.c.text].join(",") : ""
        property int painted: 0             // for checks: how often it was drawn
        onKeyChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            if (!sc.m || width < 4) return
            painted++
            const W = width, H = height
            ctx.strokeStyle = sc.rgba(sc.c.text, 0.22); ctx.lineWidth = 1
            for (const t of [0, sc.hold]) {
                const x = Math.round(t / sc.total * W) + 0.5
                ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke()
            }
            const ys = Scope.wave(sc.m, W, H, sc.total, sc.hold), N = ys.length - 1
            ctx.beginPath()
            ctx.moveTo(0, ys[0])
            for (let i = 1; i <= N; i++) ctx.lineTo(i / N * W, ys[i])
            ctx.strokeStyle = sc.rgba(sc.c.primary, sc.curve ? 0.45 : 0.75); ctx.lineWidth = 1; ctx.stroke()
        }
    }

    // The picked tile's curve over it
    Canvas {
        id: curveLayer
        objectName: "scopeCurve"
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        readonly property string key: sc.m && sc.curve ? Scope.curveKey(sc.overlay, sc.m) + String(sc.colour) + [width, height, sc.total, sc.hold].join(",") : ""
        property int painted: 0
        onKeyChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            if (!sc.m || !sc.curve || width < 4) return
            painted++
            const W = width, H = height, top = Scope.TOP, bot = H - Scope.TOP
            const Y = v => bot - v * (bot - top)
            if (sc.overlay === "pitch") {
                // The note's own pitch: the line it bends and wobbles round
                ctx.strokeStyle = sc.rgba(sc.colour, 0.25); ctx.lineWidth = 1
                ctx.beginPath(); ctx.moveTo(0, Y(0.5)); ctx.lineTo(W, Y(0.5)); ctx.stroke()
            }
            const vs = Scope.curve(sc.overlay, sc.m, W, sc.total, sc.hold), N = vs.length - 1
            ctx.beginPath()
            ctx.moveTo(0, Y(vs[0]))
            for (let i = 1; i <= N; i++) ctx.lineTo(i / N * W, Y(vs[i]))
            ctx.strokeStyle = sc.colour; ctx.lineWidth = 2; ctx.stroke()
            if (sc.overlay !== "pitch") {
                ctx.lineTo(W, bot); ctx.lineTo(0, bot); ctx.closePath()
                ctx.fillStyle = sc.rgba(sc.colour, 0.1); ctx.fill()
            }
        }
    }
}
