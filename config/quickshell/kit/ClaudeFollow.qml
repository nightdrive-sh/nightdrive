import QtQuick
import qs

// Keeps a conversation's list (ClaudeThread's, laid out from the bottom, the newest at index 0) at its newest line
// until the user scrolls away from it (#4637). The view can't be asked at the moment something changes: a row that
// grows, a line that comes or the list getting shorter under a long paste now and then leaves the newest below the
// view's end, and "is it at the end" then said no, so nothing that came after brought it back. So whether to follow is
// kept here, and only the user's own scrolling changes it: the touchpad (TouchScroll.scrolled), and the wheel or a
// finger on the screen (the view's moving).
// The view calls hold() when a row's height changes; its own height and content are watched here. An app's view needs
// the desktop's TouchScroll (linked, never a copy: Forge's copy had no scrolled, so the thread never let go, #5518).
// drawn: a row is in sight (or there are none), for ClaudeThread's turning mark while it isn't (#5060).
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
    // Reading back: a row in the middle of the view and where its top is from the view's top, so the lines that change
    // leave it there (#4150). A line that comes under a newest one half out of sight moved the rows by the spacing, and
    // one further down that grew by what it grew. From the top, not the end: the view's end moves too as it changes
    // height in the same turn (the working line under it, #5518). { fromOldest, y }: a new line doesn't change its
    // place from the oldest
    property var place: null
    function takePlace() {
        for (const at of [0.5, 0.4, 0.6]) {             // between two rows there is none
            const i = view.indexAt(1, view.contentY + view.height * at)
            const row = i < 0 ? null : view.itemAtIndex(i)
            if (row) return { fromOldest: view.count - 1 - i, y: row.y - view.contentY }
        }
        return null
    }
    // Before the lines change: also on when the newest came to the view's end without a scroll (a window made higher)
    function before() {
        if (!on && (view.count === 0 || atNewest())) on = true
        if (!on && !place) place = takePlace()
        settle.restart()
    }
    // The view at its newest end. A view whose rows all grow at once can lose them: a long conversation opened after
    // a short one (#5060) has its replies made 0 px high (a Column's height comes at its layout), they grow by
    // thousands of px together, and the view then has its rows but none made, at a place it takes for its start. A
    // position it is already at refills nothing, so the pane stayed empty until a scroll: a move of 1 px refills it
    function toBottom() {
        view.positionViewAtBeginning()
        if (view.count > 0 && !view.itemAtIndex(0)) {
            view.contentY -= 1
            view.positionViewAtBeginning()
        }
    }
    function toNewest() {
        glide.stop()
        on = true
        place = null
        toBottom()
    }
    // The ↓ button and ⌘End (ClaudeToEnd, #4948): back to the newest, gliding there as a chat app does, and following
    // again. From far up the glide starts two views away: past rows the view hasn't made it would only guess the end
    function glideToNewest() {
        on = true
        place = null
        const from = view.contentY
        toBottom()
        const to = view.contentY
        if (Math.abs(to - from) < 2) return
        view.contentY = Math.abs(to - from) > view.height * 2 ? to + (from < to ? -1 : 1) * view.height * 2 : from
        glide.to = to
        glide.restart()
    }
    property NumberAnimation glide: NumberAnimation {
        target: follow.view; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
        onFinished: { follow.toBottom(); follow.on = true }
    }
    // Once what changes now has changed, and before it is drawn
    function hold() { if (on || place) Qt.callLater(stick) }
    function stick() {
        if (view.height <= 0 || view.count === 0 || glide.running) return
        if (!on && !place) return
        view.forceLayout()
        if (on) {
            if (!atNewest()) toBottom()
            return
        }
        const row = view.itemAtIndex(view.count - 1 - place.fromOldest)
        const off = row ? row.y - view.contentY - place.y : 0
        if (Math.abs(off) > 0.5) view.contentY += off
    }
    // The view made higher or lower (a card or the working line under it coming or going, the field growing): laid out
    // from the bottom, its rows move with its end, so what you read back jumped by as much: up to half the pane for an
    // app's proposal (#5518). Read back, they stay where they are from its top. Where that would show space under the
    // newest, they keep their distance from the end instead, as before: taken to the end, the next line would find you
    // there and follow again, though you had scrolled up. Nor does the oldest come below its top
    property real seenHeight: 0
    function resized() {
        const d = view.height - seenHeight
        seenHeight = view.height
        if (!on && d !== 0 && view.count > 0 && !glide.running) {
            view.contentY += d
            const newest = view.itemAtIndex(0), oldest = view.itemAtIndex(view.count - 1)
            if (newest && newest.y + newest.height - view.contentY < view.height) view.contentY -= d
            else if (oldest && oldest.y - view.contentY > 0) view.positionViewAtEnd()
        }
        hold()
    }
    function scrolled() {
        glide.stop()                                    // the user's own scroll wins over the glide
        on = atNewest()
        place = null
    }

    // A new row gets its height over a few turns (its reply, then its pictures): the place is held until then, and not
    // longer, as a run of steps you open moves the rows as it does
    property Timer settle: Timer { interval: 200; onTriggered: follow.place = null }

    // Whether a row is in sight: the conversation's rows may come before the view has drawn them, and a pane left blank
    // meanwhile said nothing at all (#5060). Looked for down the view, as a row may fill it or the gap between two be
    // at a point
    property bool drawn: true
    function look() {
        let seen = view.count === 0 || view.height <= 0
        for (let y = 1; !seen && y < view.height; y += 12) seen = !!view.itemAt(1, view.contentY + y)
        drawn = seen
    }
    function lookLater() { Qt.callLater(look) }

    property Connections ofTouch: Connections {
        target: follow.touch
        function onScrolled() { follow.scrolled() }
    }
    property Connections ofView: Connections {
        target: follow.view
        function onContentYChanged() { if (follow.view.moving) follow.scrolled(); follow.lookLater() }
        function onMovementEnded() { follow.scrolled() }
        function onHeightChanged() { follow.resized(); follow.lookLater() }
        function onContentHeightChanged() { follow.hold(); follow.lookLater() }
        function onCountChanged() { follow.lookLater() }
    }
}
