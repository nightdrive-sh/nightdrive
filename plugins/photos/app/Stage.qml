import QtQuick

// Where an open photo is drawn: it grows out of its tile and goes back into it, slides as it is turned, and is zoomed
// and moved with the pointer. One place (rect) is worked out for the photo, and the motions go between two of them.
Item {
    id: root
    required property var store
    property var photo: null                // the one open
    property var before: null               // those beside it in the list, read ahead
    property var after: null
    signal turn(int d)                      // a swipe sideways asks for the next photo or the one before
    signal closed()                         // back in its tile
    property bool canDrag: false
    signal dragged(point at)                // a whole photo pressed and moved: where the pointer is in the window
    signal dropped()
    signal dragLost()                       // the pointer was taken away in the middle of it: dropped nowhere
    signal menuAsked(point at)

    readonly property real dpr: Screen.devicePixelRatio
    property Item front: a
    property Item back: b
    StagePicture { id: a; store: root.store }
    StagePicture { id: b; store: root.store }

    // The photo's place: fitted to the stage, times zoom, its middle cx, cy off the stage's
    property real zoom: 1
    property real cx: 0
    property real cy: 0
    readonly property bool zoomed: zoom > 1.001
    readonly property int blowUp: 3         // a small picture isn't fitted larger than this: it would be only a blur
    function fit(size) { const k = Math.min(width / size.width, height / size.height, blowUp); return Qt.size(size.width * k, size.height * k) }
    readonly property size fitted: fit(front.natural)
    readonly property real real100: front.natural.width / dpr / Math.max(1, fitted.width)       // the zoom that shows it pixel for pixel
    readonly property real farthest: Math.max(4, real100 * 2)
    function rect() {
        const w = fitted.width * zoom, h = fitted.height * zoom
        return Qt.rect(width / 2 + cx - w / 2, height / 2 + cy - h / 2, w, h)
    }
    // A zoomed photo can't leave a gap at the stage's edge
    function hold() {
        const mx = Math.max(0, (fitted.width * zoom - width) / 2), my = Math.max(0, (fitted.height * zoom - height) / 2)
        cx = Math.max(-mx, Math.min(mx, cx)); cy = Math.max(-my, Math.min(my, cy))
    }

    // The motion under way, t from 0 to 1 ---------------------------------------------------------------------------------
    property string motion: ""              // open, close, turn or zoom
    property real t: 1
    property int way: 1
    property rect tile                      // the photo's tile, for open and close
    property rect old                       // the place left: the photo's before it (turn), or its own (close)
    property var was: null                  // the zoom before (zoom)
    readonly property real shade: motion === "open" ? t : motion === "close" ? 1 - t : photo ? 1 : 0
    onTChanged: put()
    onWidthChanged: resized()
    onHeightChanged: resized()
    onFittedChanged: resized()
    // The info closed, the window grown, the photo's size known at last: shown larger it is read sharper
    function resized() { hold(); put(); if (photo && motion === "") settled.restart() }
    function lerp(p, q, t) { return p + (q - p) * t }
    function set(item, x, y, w, h, o) { item.x = x; item.y = y; item.width = w; item.height = h; item.opacity = o }
    function between(p, q, t) { set(front, lerp(p.x, q.x, t), lerp(p.y, q.y, t), lerp(p.width, q.width, t), lerp(p.height, q.height, t), 1) }
    function put() {
        if (!photo) return
        const r = rect()
        if (motion === "open") between(tile, r, t)
        else if (motion === "close") between(old, tile, t)
        else if (motion === "zoom") {
            const z = lerp(was.zoom, zoom, t), w = fitted.width * z, h = fitted.height * z
            set(front, width / 2 + lerp(was.cx, cx, t) - w / 2, height / 2 + lerp(was.cy, cy, t) - h / 2, w, h, 1)
        } else if (motion === "turn") {
            set(back, old.x - way * t * width * 0.35, old.y, old.width, old.height, 1 - t)
            set(front, r.x + way * (1 - t) * width * 0.35, r.y, r.width, r.height, t)
        } else set(front, r.x, r.y, r.width, r.height, 1)
    }
    function start(kind, ms) { motion = kind; t = 0; run.duration = ms; put(); run.restart() }
    NumberAnimation {
        id: run
        target: root; property: "t"
        from: 0; to: 1; easing.type: Easing.OutCubic
        onFinished: root.rest()
    }
    function rest() {
        const did = motion
        motion = ""
        t = 1
        back.photo = null
        if (did === "close") { photo = null; front.photo = null; closed() } else { put(); settled.restart() }
    }

    // A place in the stage's own coordinates, null for a photo out of sight: then the middle
    function from(place) { return place || Qt.rect(width / 2 - 60, height / 2 - 45, 120, 90) }
    function fresh() { zoom = 1; cx = 0; cy = 0; settled.stop(); front.sharp = false; front.pixels = 0 }
    function open(p, place) {
        run.stop()
        back.photo = null
        fresh()
        photo = p
        front.photo = p
        tile = from(place)
        start("open", 300)
    }
    function close(place) {
        run.stop()
        back.photo = null
        settled.stop()
        old = Qt.rect(front.x, front.y, front.width, front.height)
        tile = from(place)
        start("close", 260)
    }
    // Another photo in its place, from the side d says (0: at once). A key held down doesn't slide them
    function show(p, d) {
        const quick = run.running || !d
        run.stop()
        if (quick) {
            motion = ""
            back.photo = null
            fresh()
            photo = p; front.photo = p
            put()
            settled.restart()
            return
        }
        old = Qt.rect(front.x, front.y, front.width, front.height)
        const leaving = front
        front = back
        back = leaving
        back.z = 0; front.z = 1
        fresh()
        photo = p
        front.photo = p
        way = d
        start("turn", 220)
    }
    // The same photo as the library has it now
    function refresh(p) { photo = p; front.photo = p; if (motion === "") settled.restart() }

    // The photo itself is read once it stands still, as sharp as it is shown; then those beside it
    Timer {
        id: settled
        interval: 60
        onTriggered: {
            // A size the index doesn't know is no limit: the thumbnail's would keep it as small as that
            const p = root.photo, n = root.front.natural, known = p && p.width && p.height
            const most = Math.min(known ? n.width : 8192, 8192, 8192 * n.width / n.height)
            // Never less than it has: it would be read again for nothing
            root.front.pixels = Math.max(root.front.pixels, Math.ceil(Math.min(most, (known ? root.fitted.width : root.width) * root.zoom * root.dpr)))
            root.front.sharp = true
        }
    }
    component Ahead: Image {
        property var of: null
        readonly property size size: of && of.width && of.height ? root.fit(Qt.size(of.width, of.height)) : Qt.size(0, 0)
        visible: false
        asynchronous: true
        autoTransform: true
        // The same file at the same size as the stage will ask for, which then finds it read
        readonly property real pixels: of ? Math.ceil(Math.min(of.width, size.width * root.dpr)) : 0
        sourceSize: of ? root.front.box(pixels, Qt.size(of.width, of.height)) : undefined
        source: of && pixels > 0 && root.front.whole && root.motion === "" ? root.store.whole(of, root.store.pictureCount) : ""
    }
    Ahead { of: root.after }
    Ahead { of: root.before }

    // Zooming ----------------------------------------------------------------------------------------------------------
    function zoomTo(z, x, y, smooth) {
        if (!photo || motion === "close") return
        z = Math.max(1, Math.min(farthest, z))
        const k = z / zoom, px = x === undefined ? 0 : x - width / 2, py = y === undefined ? 0 : y - height / 2
        if (run.running) { run.stop(); rest() }
        was = { zoom: zoom, cx: cx, cy: cy }
        cx = px * (1 - k) + cx * k
        cy = py * (1 - k) + cy * k
        zoom = z
        hold()
        if (smooth) start("zoom", 200); else { put(); settled.interval = 200; settled.restart() }
    }
    function by(k, x, y) { zoomTo(zoom * k, x, y, true) }
    // Whole, or pixel for pixel (a photo smaller than the window: twice as large)
    function toggle(x, y) { zoomTo(zoomed ? 1 : real100 > 1.15 ? real100 : 2, x, y, true) }
    function pan(x, y) { if (run.running) { run.stop(); rest() } cx += x; cy += y; hold(); put() }

    MouseArea {
        anchors.fill: parent
        z: 2
        enabled: root.photo !== null
        cursorShape: root.quiet ? Qt.BlankCursor : !root.zoomed ? Qt.ArrowCursor : pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        property real lastX: 0
        property real lastY: 0
        property bool held: false           // by the left button, no menu asked meanwhile
        property bool dragging: false
        onPressed: e => {
            if (dragging) return            // the other button in the middle of a drag
            lastX = e.x; lastY = e.y
            held = e.button === Qt.LeftButton
            if (!held) root.menuAsked(Qt.point(e.x, e.y))
        }
        onReleased: e => { if (e.button !== Qt.LeftButton) return; if (dragging) root.dropped(); dragging = false; held = false }
        onCanceled: { if (dragging) root.dragLost(); dragging = false; held = false }
        onPositionChanged: e => {
            if (!held || !(e.buttons & Qt.LeftButton)) return
            if (!root.zoomed || dragging) {
                if (dragging || root.canDrag && Math.hypot(e.x - lastX, e.y - lastY) > 8) { dragging = true; root.dragged(mapToItem(null, e.x, e.y)) }
                return
            }
            root.pan(e.x - lastX, e.y - lastY)
            lastX = e.x; lastY = e.y
        }
        onDoubleClicked: e => { if (e.button === Qt.LeftButton) root.toggle(e.x, e.y) }
    }
    property bool quiet: false              // the pointer rests: hidden with the buttons
    WheelHandler {
        target: null
        acceptedDevices: PointerDevice.Mouse
        onWheel: e => root.zoomTo(root.zoom * Math.pow(1.0016, e.angleDelta.y), e.x, e.y, false)
    }
    // Two fingers move a zoomed photo; sideways over a whole one they turn it, once for a swipe
    WheelHandler {
        target: null
        acceptedDevices: PointerDevice.TouchPad
        property real slid: 0
        property real slidAt: 0
        onWheel: e => {
            const dx = e.pixelDelta.x || e.angleDelta.x / 2, dy = e.pixelDelta.y || e.angleDelta.y / 2
            if (e.modifiers & Qt.ControlModifier) return root.zoomTo(root.zoom * Math.exp(dy * 0.012), e.x, e.y, false)
            if (root.zoomed) return root.pan(dx, dy)
            if (Date.now() - slidAt > 260) slid = 0
            slidAt = Date.now()
            const had = Math.abs(slid) >= 60
            slid += dx
            if (!had && Math.abs(slid) >= 60 && Math.abs(dx) >= Math.abs(dy)) root.turn(slid < 0 ? 1 : -1)
        }
    }
    PinchHandler {
        target: null
        property real start: 1
        onActiveChanged: if (active) start = root.zoom
        onActiveScaleChanged: if (active) root.zoomTo(start * activeScale, centroid.position.x, centroid.position.y, false)
    }
}
