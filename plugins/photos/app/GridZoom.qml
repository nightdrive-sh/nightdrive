import QtQuick
import "Rows.js" as Rows

// From one size of the timeline to the next (#5720's demo): the page as it was grows or shrinks around the photo under the
// pointer while the new one comes in over it, so the eye keeps its place. The old page is a picture of it, taken as the
// step is asked for. A pinch moves the page with the fingers and takes the step when it is nearer to it; let go in
// between, it settles back.
Item {
    id: root
    required property var grid
    readonly property int ms: 280

    // What the page is moved by: scaled around a point of the window, then moved
    readonly property list<QtObject> moves: [
        Scale { origin.x: root.px; origin.y: root.py; xScale: root.k; yScale: root.k },
        Translate { x: root.dx; y: root.dy }
    ]
    property real px: 0
    property real py: 0
    property real dx: 0
    property real dy: 0
    property real k: 1

    // One step around x, y (the window's; else the picked photo if in sight, else the middle)
    property var next: null
    // The step it is at or on its way to: a key pressed again before the picture is taken goes on from there
    function going() { return next ? next.step : grid.step }
    function to(step, x, y) {
        const g = root.grid, n = Math.max(0, Math.min(g.steps - 1, step))
        if (next) { next.step = n; return }
        if (n === g.step || !g.count) { if (n !== g.step) g.step = n; return }
        if (move.running) move.complete()
        const p = x === undefined && g.index >= 0 ? g.place(g.index) : null
        next = p ? { step: n, x: p.x + p.width / 2, y: p.y + p.height / 2 }
                 : { step: n, x: x === undefined ? width / 2 : x, y: y === undefined ? height / 2 : y }
        shot.opacity = 0.01                     // drawn, as it must be to be taken, and not seen over a pinched page
        shot.visible = true
        shot.scheduleUpdate()
        late.restart()
    }
    // The picture is taken as the next frame is drawn, and a window that isn't drawn takes none
    Timer { id: late; interval: 80; onTriggered: root.go() }

    function go() {
        late.stop()
        if (!next) return
        const g = root.grid, v = g.view, n = next, y0 = v.contentY
        next = null
        const i = Rows.near(g.lay, n.x - g.edge, n.y + y0, height), a = g.lay.tiles[i]
        const fx = clamp((n.x - g.edge - a.x) / a.w), fy = clamp((n.y + y0 - a.y) / a.h)
        ax = g.edge + a.x + a.w * fx; ay = a.y + a.h * fy - y0
        g.step = n.step
        g.layOut()
        const b = g.lay.tiles[i]
        g.scrollTo(y0 < 8 ? 0 : b.y + b.h * fy - n.y)           // at the page's top it stays there
        bx = g.edge + b.x + b.w * fx; by = b.y + b.h * fy - v.contentY
        s = Math.max(0.35, Math.min(3, b.h / a.h))
        s0 = live
        live = 1
        g.more = height / 2                                     // the new page is smaller than the window at first
        g.look()
        t = 0
        place()
        move.start()
    }
    function clamp(v) { return Math.max(0, Math.min(1, v)) }
    function lerp(a, b, t) { return a + (b - a) * t }

    // t: from the old page's place (ax, ay; at scale s0) to the new one's (bx, by; the old page s times larger there)
    property real t: 1
    property real ax: 0
    property real ay: 0
    property real bx: 0
    property real by: 0
    property real s: 1
    property real s0: 1
    onTChanged: place()
    function place() {
        const x = lerp(ax, bx, t), y = lerp(ay, by, t)
        px = bx; py = by; dx = x - bx; dy = y - by
        k = lerp(s0 / s, 1, t)
        grid.view.opacity = t
        old.xScale = lerp(s0, s, t)
        shift.x = x - ax; shift.y = y - ay
        shot.opacity = 1 - t * t
    }
    NumberAnimation {
        id: move
        target: root; property: "t"
        from: 0; to: 1; duration: root.ms; easing.type: Easing.OutCubic
        onFinished: root.rest()
    }
    function rest() {
        t = 1
        k = 1; dx = 0; dy = 0
        grid.view.opacity = 1
        shot.visible = false
        grid.more = 200
        grid.trim()
    }
    ShaderEffectSource {
        id: shot
        width: root.width; height: root.height
        visible: false
        live: false
        sourceItem: root.grid.view
        onScheduledUpdateCompleted: if (root.next) Qt.callLater(root.go)
        transform: [
            Scale { id: old; origin.x: root.ax; origin.y: root.ay; yScale: xScale },
            Translate { id: shift }
        ]
    }

    // The pinch --------------------------------------------------------------------------------------------------------
    property real live: 1
    function pinch(by, x, y) {
        const g = root.grid
        if (move.running || next || !g.count) return
        const up = by > 1, edge = up ? g.step === g.steps - 1 : g.step === 0
        // At the last size it gives a little and no more
        live = Math.max(edge ? 0.94 : 0.5, Math.min(edge ? 1.06 : 2, live * (edge ? 1 + (by - 1) * 0.2 : by)))
        px = x; py = y; dx = 0; dy = 0
        k = live
        if (!edge && live > 1.24) to(g.step + 1, x, y)
        else if (!edge && live < 0.8) to(g.step - 1, x, y)
    }
    function letGo() { if (!next && !move.running && live !== 1) back.start() }
    NumberAnimation { id: back; target: root; property: "live"; to: 1; duration: 160; easing.type: Easing.OutCubic }
    onLiveChanged: if (back.running) k = live
    PinchHandler {
        id: fingers
        target: null
        property real was: 1
        onActiveChanged: { was = 1; if (!active) root.letGo() }
        onActiveScaleChanged: {
            if (!active) return
            root.pinch(activeScale / was, centroid.position.x, centroid.position.y)
            was = activeScale
        }
    }
    // Ctrl and the wheel, or two fingers
    WheelHandler {
        target: null
        acceptedModifiers: Qt.ControlModifier
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => {
            if (e.hasPixelDelta || Math.abs(e.angleDelta.y) < 120) {
                root.pinch(Math.exp((e.pixelDelta.y || e.angleDelta.y / 2) * 0.009), e.x, e.y)
                settle.restart()
            } else root.to(root.grid.step + Math.sign(e.angleDelta.y), e.x, e.y)
        }
    }
    Timer { id: settle; interval: 140; onTriggered: root.letGo() }
}
