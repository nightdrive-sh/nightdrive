import QtQuick
import "kit/Swipe.js" as Swipe
import "kit/Scroll.js" as Scroll

// Turning the page with two fingers on the touchpad, and with the mouse's wheel (#5652): put it inside a horizontal
// ListView that shows a page at a time (Front's pages, an article's or book's pages, a PDF's spreads) and turn on
// turn(d). The page follows the fingers and turns when they lift after a short swipe or a quick flick; a vertical
// scroll doesn't turn it (the rule: the kit's Swipe.js). A wheel's notch turns a page, either axis.
// A MouseArea over the list, not a WheelHandler: a WheelHandler at rest isn't given an event off its orientation (a
// vertical one, the old handler here, no purely sideways swipe; a horizontal one no wheel notch down, nor the
// touchpad's zero ScrollBegin), and those went to the ListView's own wheel scrolling, which turned the page only once
// dragged past half its width (#5652). This one takes every wheel event, so the ListView gets none, and no buttons:
// clicks, taps and hover reach the pages under it.
MouseArea {
    id: h
    required property ListView listView
    signal turn(int d)
    readonly property bool ownsSwipe: true      // not the window's back and forward here (the kit's AppSwipeNav)

    parent: listView                // the Flickable itself, over its content, not in the content that moves
    anchors.fill: parent
    acceptedButtons: Qt.NoButton

    // The touchpad's gesture, from the fingers' first move to their lift
    property real dx: 0             // content px, + = fingers to the right (the page before comes in)
    property real dy: 0
    property string axis: ""        // Swipe.lock's: "x" a page swipe, "y" a scroll, "" not yet decided
    property var samples: []        // [time ms, dx] of the last speedWindow, for the lift's speed
    property double lastT: 0
    property real restX: 0          // the page's own contentX, where it springs back to
    property real acc: 0            // a wheel's angle, towards a notch

    function canGo(d) { const i = listView.currentIndex + d; return i >= 0 && i < listView.count }

    // One touchpad event at `now` (ms), the fingers' pixelDelta
    function feed(now, px, py) {
        const t = Swipe.TUNING
        if (samples.length === 0 && axis === "" && dx === 0 && dy === 0) {
            spring.stop()
            restX = listView.currentItem ? listView.currentItem.x : listView.contentX
        }
        const mx = px * Scroll.TUNING.touchScale
        dx += mx
        dy += py * Scroll.TUNING.touchScale
        if (axis === "") axis = Swipe.lock(dx, dy)
        samples = samples.filter(s => now - s[0] <= t.speedWindow).concat([[now, mx]])
        lastT = now
        if (axis === "x") listView.contentX = restX + Swipe.follow(-dx, listView.width, canGo(-1), canGo(1))
        idle.restart()
    }
    // The fingers lifted at `now`: turn, or back to the page
    function lift(now) {
        idle.stop()
        const was = axis, d = Swipe.decide(dx, Swipe.speedAt(samples, now))
        dx = 0; dy = 0; axis = ""; samples = []
        if (was !== "x") return
        const at = listView.currentIndex
        if (d !== 0) turn(d)
        // No turn, or none to make (the last page): back where it was. A turn's own motion starts from where the
        // fingers left the page.
        if (listView.currentIndex === at) { spring.from = listView.contentX; spring.to = restX; spring.start() }
    }

    onWheel: e => {
        const now = Date.now()
        if (e.phase === Qt.ScrollEnd) lift(now)
        else if (e.pixelDelta.x !== 0 || e.pixelDelta.y !== 0) feed(now, e.pixelDelta.x, e.pixelDelta.y)
        else if (e.angleDelta.x !== 0 || e.angleDelta.y !== 0) {
            // A wheel: one turn a notch (a free-spinning wheel's stream of them, one turn until it pauses)
            if (cool.running) { cool.restart(); return }
            acc += Math.abs(e.angleDelta.x) > Math.abs(e.angleDelta.y) ? -e.angleDelta.x : -e.angleDelta.y
            if (Math.abs(acc) >= 120) { turn(acc > 0 ? 1 : -1); acc = 0; cool.restart() }
        }
    }

    property Timer cool: Timer { interval: 280 }
    // In case no ScrollEnd comes (libinput sends one when the fingers lift): a long rest counts as the lift
    property Timer idle: Timer { interval: 500; onTriggered: h.lift(h.lastT + Swipe.TUNING.liftGap + 1) }
    property NumberAnimation spring: NumberAnimation {
        target: h.listView; property: "contentX"; duration: 220; easing.type: Easing.OutCubic
    }
    // A page set meanwhile (a key, the wheel, a book's next part put in place) is where the list goes now: the spring
    // would pull it back to the old page's place
    Connections {
        target: h.listView
        function onCurrentIndexChanged() { h.spring.stop() }
        function onCountChanged() { h.spring.stop() }
    }
}
