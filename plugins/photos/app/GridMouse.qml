import QtQuick
import "Rows.js" as Rows

// The pointer on the timeline: a click picks a photo, with ⌘ marks it, with ⇧ all from the last one on; a double click
// opens it, a right click has its menu, and pressed and moved it is dragged, with the marked ones if it is one of them.
MouseArea {
    id: root
    required property var grid
    property var ghost: null                // PhotoDrag, none where nothing is dragged
    readonly property int over: containsMouse && !grid.c.pointerAway ? Rows.hit(grid.lay, mouseX - grid.edge, mouseY) : -1
    signal menuAsked(bool photo, point at)
    hoverEnabled: true
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    cursorShape: over >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor

    // The photo pressed on, for as long as it may become a drag: by its path, as others may come above it meanwhile
    property string down
    function pressedOn() { const i = down ? grid.lay.at.get(grid.nowOf(down)) : undefined; return i === undefined ? -1 : i }
    property point from
    property bool dragging: false
    readonly property int far: 8            // px before a press is a drag
    function held(e) { return e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.ShiftModifier) }

    onPressed: e => {
        if (dragging) return                // the other button in the middle of a drag
        const marks = grid.marks, i = Rows.hit(grid.lay, e.x - grid.edge, e.y), p = grid.photos[i]
        grid.forceActiveFocus()
        down = ""
        if (e.button === Qt.RightButton) {
            if (p) { if (!marks.has(p.file)) marks.clear(); grid.file = p.file }
            menuAsked(!!p, Qt.point(e.x, e.y))
            return
        }
        from = Qt.point(e.x, e.y)
        down = p ? p.file : ""
        // With ⇧ the photo picked before is where the stretch begins
        if (p && !held(e)) grid.file = p.file
    }
    onPositionChanged: e => {
        if (!down || !ghost || !(e.buttons & Qt.LeftButton)) return
        const at = mapToItem(null, e.x, e.y)
        if (!dragging) {
            if (Math.hypot(e.x - from.x, e.y - from.y) < far) return
            const p = grid.photos[pressedOn()], marks = grid.marks
            if (!p) { down = ""; return }
            if (!marks.has(p.file)) { marks.clear(); grid.file = p.file }
            dragging = ghost.start(marks.count ? marks.rows() : [p], p)
            if (!dragging) { down = ""; return }
        }
        ghost.over(at)
    }
    onReleased: e => {
        if (e.button !== Qt.LeftButton) return
        if (dragging) { dragging = false; down = ""; ghost.end(); return }
        const i = pressedOn(), p = grid.photos[i], marks = grid.marks
        down = ""
        if (!p) { if (!held(e)) marks.clear(); return }
        if (e.modifiers & Qt.ShiftModifier) marks.stretch(i)
        else if (held(e)) marks.toggle(i)
        else { marks.clear(); marks.anchor = p.file }
        grid.file = p.file
    }
    onCanceled: { if (dragging) ghost.cancel(); dragging = false; down = "" }
    onDoubleClicked: e => { if (e.button === Qt.LeftButton && !held(e) && over >= 0) { down = ""; grid.opened(over) } }
}
