import QtQuick
import qs

// Keeps a conversation's list at its last line until the user scrolls away from it (#5674), as the kit's ClaudeFollow
// does for the Claude threads. The view can't be asked where it is right after it was moved: rows get their full height
// (wrapped lines, a burst's) while and after the view is put at its end, which leaves it short of the end. "Is it at
// the end" then said no, so nothing brought it there, and the short spot was kept as the place one was reading. So
// whether to follow is kept here (on), and only the user's own scrolling lets go of it: the touchpad
// (TouchScroll.scrolled), the wheel or a finger (the view's moving), and the keys (scrolled(), ConversationView.scroll).
QtObject {
    id: follow
    required property ListView view
    required property TouchScroll touch
    property bool ready: true           // the lines are placed: before that, the one placing them moves the view
    property bool on: true
    // Lines came while the user was away (#5716): the end is followed only until row stop, the New line, is in the middle
    // of the view, so they find where they were. Their own scroll, or the ↓, ends it
    property bool marked: false
    property int stop: -1
    signal moved()                      // the view was put at its end, or the user scrolled

    readonly property real endY: view.originY + view.contentHeight + view.bottomMargin - view.height
    // Now, for the ↓ ball
    readonly property bool there: (view.contentY, view.contentHeight, view.height, atEnd())
    // A pixel's slack: a fractional scale leaves contentY a hair above the bottom
    function atEnd() { return view.atYEnd || view.contentHeight <= view.height || view.contentY >= endY - 1 }

    // The end is known only once the last row is made: before that contentHeight guesses the rows below by the ones made,
    // and a long paste among short lines put the "end" far above the real one
    function lastMade() { return view.count === 0 || !!view.itemAtIndex(view.count - 1) }

    // One call may stop short, as the rows it makes grow: again until it is there, a few times at most. Moving the view
    // ends a scroll still running, whose movementEnded comes before the view is there: not the user's (putting)
    property bool putting: false
    function toEnd() {
        glide.stop()
        putting = true
        on = true
        view.positionViewAtEnd()
        for (let i = 0; i < 4 && !atEnd(); i++) { view.forceLayout(); view.positionViewAtEnd() }
        putting = false
        moved()
    }
    function keepUp() { if (marked && stop > 0) centre(stop); else toEnd() }
    // Row i in the middle of the view, or the end where the lines under it don't fill the rest
    function centre(i) {
        view.positionViewAtIndex(i, ListView.Center)
        const row = view.itemAtIndex(i)
        settleAt(row ? row.y + (row.height - view.height) / 2 : view.contentY)
    }
    // The view at y, no further up than its first line, or at the end where y is past it
    function settleAt(y) {
        glide.stop()
        if (y < endY - 1 || !lastMade()) {
            putting = true
            view.contentY = Math.max(view.originY - view.topMargin, y)
            putting = false
        }
        if (Math.max(y, view.contentY) >= endY - 1 && lastMade()) { toEnd(); return }
        on = false
        moved()
    }
    // The ball and End (⌘End): to the latest line, gliding the last two screens of the way as the Claude threads do
    function glideToEnd() {
        const from = view.contentY
        marked = false
        toEnd()
        const to = view.contentY
        if (Math.abs(to - from) < 2) return
        view.contentY = Math.max(from, to - view.height * 2)
        glide.to = to
        glide.start()
    }
    property NumberAnimation glide: NumberAnimation {
        target: follow.view; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
        onFinished: follow.toEnd()
    }
    function scrolled() {
        if (putting) return
        marked = false
        glide.stop()                    // the user's own scroll wins over the glide
        on = atEnd() && lastMade()
        moved()
    }

    // Once what changes now has changed, and before it is drawn; still following then (a scroll meanwhile let go of it)
    function hold() { if (on && ready) Qt.callLater(stick) }
    function stick() { if (on && ready && !glide.running && !atEnd()) keepUp() }

    property Connections ofTouch: Connections {
        target: follow.touch
        function onScrolled() { follow.scrolled() }
    }
    property Connections ofView: Connections {
        target: follow.view
        function onContentYChanged() { if (follow.view.moving) follow.scrolled() }
        function onMovementEnded() { follow.scrolled() }
        function onContentHeightChanged() { follow.hold() }
        // A card over the field (NameCard, the person away) shortens the view: one at the end stays there. A window
        // made higher may bring the end into view with no scroll: followed from then on
        function onHeightChanged() { if (follow.ready && !follow.on && follow.atEnd()) follow.on = true; follow.hold() }
    }
}
