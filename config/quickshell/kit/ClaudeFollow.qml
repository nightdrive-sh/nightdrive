import QtQuick
import qs

// Keeps a conversation's list (ClaudeThread's, laid out from the bottom, the newest at index 0) at its newest line
// until the user scrolls away from it (#4637). The view can't be asked at the moment something changes: a row that
// grows, a line that comes or the list getting shorter under a long paste now and then leaves the newest below the
// view's end, and "is it at the end" then said no, so nothing that came after brought it back. So whether to follow is
// kept here, and only the user's own scrolling changes it: the touchpad (TouchScroll.scrolled), and the wheel or a
// finger on the screen (the view's moving).
// The view calls hold() when a row's height changes; its own height and content are watched here.
QtObject {
    id: follow
    required property ListView view
    required property TouchScroll touch
    property bool on: true

    // The newest row's end is the view's end. Read from the row: the view's own atYEnd goes by its estimate of the
    // rows it hasn't made
    function atNewest() {
        const row = view.itemAtIndex(0)
        return !!row && Math.abs(row.y + row.height - view.contentY - view.height) <= 2
    }
    // Reading back: a row in the middle of the view and where its top is from the view's end, so the lines that change
    // leave it there (#4150). A line that comes under a newest one half out of sight moved the rows by the spacing, and
    // one further down that grew by what it grew. { fromOldest, y }: a new line doesn't change its place from the oldest
    property var place: null
    function takePlace() {
        for (const at of [0.5, 0.4, 0.6]) {             // between two rows there is none
            const i = view.indexAt(1, view.contentY + view.height * at)
            const row = i < 0 ? null : view.itemAtIndex(i)
            if (row) return { fromOldest: view.count - 1 - i, y: row.y - view.contentY - view.height }
        }
        return null
    }
    // Before the lines change: also on when the newest came to the view's end without a scroll (a window made higher)
    function before() {
        if (!on && (view.count === 0 || atNewest())) on = true
        if (!on && !place) place = takePlace()
        settle.restart()
    }
    function toNewest() {
        on = true
        place = null
        view.positionViewAtBeginning()
    }
    // Once what changes now has changed, and before it is drawn
    function hold() { if (on || place) Qt.callLater(stick) }
    function stick() {
        if (view.height <= 0 || view.count === 0) return
        if (!on && !place) return
        view.forceLayout()
        if (on) {
            if (!atNewest()) view.positionViewAtBeginning()
            return
        }
        const row = view.itemAtIndex(view.count - 1 - place.fromOldest)
        const off = row ? row.y - view.contentY - view.height - place.y : 0
        if (Math.abs(off) > 0.5) view.contentY += off
    }
    function scrolled() {
        on = atNewest()
        place = null
    }

    // A new row gets its height over a few turns (its reply, then its pictures): the place is held until then, and not
    // longer, as a run of steps you open moves the rows as it does
    property Timer settle: Timer { interval: 200; onTriggered: follow.place = null }

    property Connections ofTouch: Connections {
        target: follow.touch
        function onScrolled() { follow.scrolled() }
    }
    property Connections ofView: Connections {
        target: follow.view
        function onContentYChanged() { if (follow.view.moving) follow.scrolled() }
        function onMovementEnded() { follow.scrolled() }
        function onHeightChanged() { follow.hold() }
        function onContentHeightChanged() { follow.hold() }
    }
}
