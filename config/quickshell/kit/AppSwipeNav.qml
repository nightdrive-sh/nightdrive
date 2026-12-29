import QtQuick
import qs
import "Swipe.js" as Swipe
import "Scroll.js" as Scroll

// Two fingers sideways on the touchpad go back and forward (#6210): fingers to the left back, to the right forward (Jari,
// 29.12.2026), as the same swipe turns Reader's pages: the way the desktop scrolls, natural_scroll being off. AppMouseNav has one, so an app gets both with it. The rule is Reader's page swipe's (Swipe.js): the
// first few pixels decide between a swipe and a scroll, and it goes when the fingers lift far enough or fast enough.
// One swipe is one step. An arrow slides in from the window's edge as far as the fingers go, and fills once lifting them would go;
// where there is nothing to go to none comes, and the fingers' events go on as if this weren't here.
//
// A MouseArea over the window that lets the wheel's events through, not a WheelHandler, which at rest isn't given an
// event off its orientation (PageSwipe.qml, #5652). It is asked before what is under it, so it looks there itself:
// a view that scrolls sideways has the swipe, and so has any item with `ownsSwipe: true` (one that handles the swipe
// itself, or a layer over the window: a menu, a panel, the key sheet).
MouseArea {
    id: h
    required property Item nav      // AppMouseNav: canBack, canForward, back(), forward()

    acceptedButtons: Qt.NoButton    // clicks, taps and hover go to what is under it

    // natural_scroll = false (hypr/input.lua): fingers to the right give a negative delta, as in SwipeOff.qml
    property real direction: -1

    property bool live: false       // between the fingers' first event and their lift
    property real dx: 0             // content px, + = fingers to the right
    property real dy: 0
    property string axis: ""        // Swipe.lock's; "y" also for a swipe that isn't ours
    property int way: 0             // the swipe is ours: 1 fingers to the left (back), -1 to the right (forward)
    property var samples: []        // [time ms, dx] of the last speedWindow, for the lift's speed
    readonly property real gone: way === 0 ? 0 : Math.max(0, -way * dx)     // px towards its way
    readonly property bool ready: way !== 0 && gone >= Swipe.TUNING.distance

    readonly property int backWay: 1
    function can(d) { return d === backWay ? nav.canBack : nav.canForward }
    function reset() { idle.stop(); live = false; dx = 0; dy = 0; axis = ""; way = 0; samples = [] }
    onEnabledChanged: if (!enabled) reset()

    // Whether something under the point (window coordinates) has the sideways swipe itself. The whole tree, as a layer
    // over the window or a child outside its parent isn't found by the parents' places; only once a swipe, though.
    function owned(item, x, y) {
        if (!item.visible || item === h) return false
        const has = item.ownsSwipe === true || item.flickableDirection !== undefined && item.interactive
            && item.flickableDirection !== Flickable.VerticalFlick && item.contentWidth > item.width + 1
        if ((has || item.clip) && !item.contains(item.mapFromItem(null, x, y))) return false
        if (has) return true
        // By number: an app's item may have a `children` of its own (Files' Archive), an object with no length
        const kids = item.children
        for (let i = 0; i < (kids.length || 0); i++) if (kids[i].visible !== undefined && owned(kids[i], x, y)) return true
        return false
    }

    // One event at `now` (ms), the fingers' own way (px + = to the right), at x, y here. true: it was the swipe's, and nobody else's
    function feed(now, px, py, x, y) {
        const t = Swipe.TUNING
        live = true
        const mx = px * Scroll.TUNING.touchScale
        dx += mx
        dy += py * Scroll.TUNING.touchScale
        samples = samples.filter(s => now - s[0] <= t.speedWindow).concat([[now, mx]])
        idle.restart()
        if (axis === "") {
            const to = dx < 0 ? 1 : -1
            axis = Swipe.lock(dx, dy)
            if (axis === "x") {
                const at = h.mapToItem(null, x, y)
                if (can(to) && !owned(h.Window.contentItem, at.x, at.y)) { mark.side = to === backWay ? -1 : 1; way = to }
                else axis = "y"
            }
        } else if (way !== 0 && Swipe.lock(dx, dy) === "y") {      // it turned into a scroll: the list's again
            way = 0
            axis = "y"
        }
        return way !== 0
    }
    // The fingers lifted at `now`. The step comes once Qt is done with the event: it goes on from here to what is under
    // the pointer, by a list of items made before, and a page left at once took its rows from that list (Tasks crashed)
    function lift(now) {
        const to = way, fires = to !== 0 && can(to) && Swipe.decide(dx, Swipe.speedAt(samples, now)) === to
        reset()
        if (!fires) return
        mark.went()
        Qt.callLater(step, to)
    }
    // What was there to go to may be gone by now, or a panel open over the window
    function step(to) {
        if (!enabled || !can(to)) return
        if (to === backWay) nav.back(); else nav.forward()
    }

    onWheel: e => take(e)
    function take(e) {
        const now = Date.now()
        // The lift goes on too: a Flickable that had the first pixels would be left mid-scroll without it
        e.accepted = false
        if (e.phase === Qt.ScrollEnd) { if (live) lift(now); else reset() }
        else if (e.phase === Qt.ScrollBegin || e.phase === Qt.ScrollUpdate) {
            if (e.phase === Qt.ScrollBegin) reset()
            // A mouse's wheel has neither phases nor pixels; with Ctrl the fingers zoom
            if ((e.pixelDelta.x !== 0 || e.pixelDelta.y !== 0) && !(e.modifiers & Qt.ControlModifier))
                e.accepted = feed(now, e.pixelDelta.x * direction, e.pixelDelta.y, e.x, e.y)
        }
    }

    // The lift never came (the pointer went to another window meanwhile): the arrow goes, and nothing happens. What is
    // left of the gesture, if the fingers only rested, is a scroll's: it mustn't step once more.
    Timer { id: idle; interval: 2000; onTriggered: { h.reset(); h.axis = "y" } }

    Rectangle {
        id: mark
        objectName: "swipeMark"
        property int side: -1                   // the edge it slides in from, as Brave's: -1 the left (back), 1 the right, whichever way the fingers go
        property real out: Math.min(1, h.gone / Swipe.TUNING.distance)      // 0 behind the edge, 1 all in sight
        property bool full: h.ready || leaving.running
        // Gone somewhere: a quick flick shows it whole too, for a moment
        function went() { leaving.restart() }
        readonly property real shown: leaving.running ? 1 : out
        Behavior on out { enabled: h.way === 0; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }

        readonly property real travel: 104      // px from behind the edge to where it stops, once letting go would go
        width: 40; height: 40; radius: 20
        y: (h.height - height) / 2
        x: side < 0 ? -width + shown * travel : h.width - shown * travel
        visible: shown > 0
        opacity: leaving.running ? leaving.left : 0.35 + 0.65 * shown
        color: full ? Theme.accent : Theme.bg
        border.width: 1
        border.color: full ? Theme.accent : Theme.border
        Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: Icons.g(mark.side < 0 ? "arrow-left" : "arrow-right")
            font.family: Icons.family; font.pixelSize: 20
            color: mark.full ? Theme.bg : Theme.text
        }
        NumberAnimation {
            id: leaving
            property real left: 1
            target: leaving; property: "left"; from: 1; to: 0; duration: 260; easing.type: Easing.InQuad
        }
    }
}
