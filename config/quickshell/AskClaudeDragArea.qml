import QtQuick

// The empty parts of Ask Claude's boxes (its field's, AskClaudeFieldBox, and its card's, AskClaudePanel): a drag there
// moves the whole (dragged: dx, dy since the press; done once let go, AskClaudeStack keeps the place), a double click
// brings it back to the centre (recentred), and letGo says a press ended, dragged or a click (the box's own). Under everything else in its box,
// so the text, the buttons and the chips keep their own clicks. Off in a window of its own (draggable false): then only
// clicks.
MouseArea {
    id: d
    property bool draggable: true
    property int openCursor: Qt.ArrowCursor   // the cursor over it before a drag
    signal dragged(real dx, real dy, bool done)
    signal recentred()
    signal letGo(bool moved)

    // --- Tunables ---
    readonly property int slop: 3            // px the pointer moves before a press is a drag

    property point from
    property point by                        // the last move, for a drag cut off before its release
    property bool moved: false
    cursorShape: draggable && pressed && moved ? Qt.ClosedHandCursor : openCursor
    // Scene coordinates, which don't move with the box as it follows the pointer
    function scene(m) { return mapToItem(null, m.x, m.y) }
    onPressed: m => { from = scene(m); moved = false }
    onPositionChanged: m => {
        if (!draggable) return
        const q = scene(m)
        if (!moved && Math.abs(q.x - from.x) + Math.abs(q.y - from.y) <= slop) return
        moved = true
        by = Qt.point(q.x - from.x, q.y - from.y)
        dragged(by.x, by.y, false)
    }
    onReleased: m => {
        const was = moved
        if (moved) { const q = scene(m); dragged(q.x - from.x, q.y - from.y, true) }
        moved = false
        letGo(was)
    }
    // Closed mid-drag (Esc, Hyper Space): it ends where it was, as a release there would (review, #5486)
    onCanceled: { if (moved) dragged(by.x, by.y, true); moved = false }
    onDoubleClicked: if (draggable) recentred()
}
