import QtQuick
import "select.js" as Select

// The roll's mouse (PianoRoll.qml), out of it for its size: a press on an empty cell makes a note (as long as the last
// one), dragging right makes it longer and up or down changes its pitch; a press on a note moves it, on its right end
// resizes it. On a drum track a drag paints a hit on every cell it passes; on another a Shift drag repeats a note a grid
// step along its row (#5326, select.js repeat), dragging back taking them off, the new notes selected. The right button
// erases what it passes, and so does a double click. Every note heard as it is drawn. The changes are made on the roll's
// copy (work) and become the song's (one undo step) when the button is let go.
// A Ctrl drag, or a middle-button drag, draws a selection box (#5278); a Ctrl or middle click puts a note in it or takes
// it out. An Alt click draws a triad from the scale on the clicked key (#5325, PianoRoll.drawChord), selected. Dragging a
// selected note moves them all. The box's, the selection's move and the repeat's functions take the pointer in the
// roll's content, as the events give it; IPC and the tests call them too (RollTests.qml), as a test window gets keys but
// no mouse.
// The Select tool (roll.tool, #5381) draws nothing with the left button: a click on a note makes it the selected one (⇧
// adds it or takes it out, as Ctrl does with either tool), a drag on it moves the selection (an unselected one alone),
// and a drag on the empty grid is the box (⇧: added to the selection); a click on the empty grid lets the selection
// go. What isn't drawing stays as in Draw: Ctrl and middle clicks and boxes, the right button's erasing, the wheel's
// velocity and scrolling. A note's right end, ⌥'s chord, ⇧'s repeat and a double click's erasing are Draw's alone.
MouseArea {
    id: pen
    required property Item roll
    required property Item canvas
    acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
    hoverEnabled: true
    readonly property bool selecting: roll.tool === "select"
    cursorShape: roll.mode === "move" || roll.mode === "moveSel" && selecting ? Qt.ClosedHandCursor
               : roll.mode === "resize" || hoverEdge ? Qt.SizeHorCursor
               : roll.mode === "erase" ? Qt.ForbiddenCursor
               : selecting ? Qt.ArrowCursor : Qt.CrossCursor
    property bool hoverEdge: false
    property bool changed: false
    // A box (or a Ctrl click): where it began, where the pointer is, the selection before it, and whether the
    // pointer went far enough to be a box rather than a click
    property point from: Qt.point(0, 0)
    property point to: Qt.point(0, 0)
    property var base: []
    property bool boxed: false
    property bool adding: false         // a Select ⇧ box: what it takes is added to base rather than replacing it
    // A Select press on a note already among others selected: the drag moves them all, but let go unmoved it was a
    // click, which leaves that note the only one selected (review)
    property int narrowTo: -1
    // Moving the selection: the notes as they were, and the rows then (a row a note leaves may go)
    property var origin: []
    property var rows0: []
    property int pressRow: 0
    // A Shift drag's repeat: the row's key and the beat where it began; the notes as they were are origin
    property int repeatKey: -1
    property real repeatFrom: 0

    // The selection box while it is drawn
    Rectangle {
        visible: pen.roll.mode === "box" && pen.boxed
        x: Math.min(pen.from.x, pen.to.x); y: Math.min(pen.from.y, pen.to.y)
        width: Math.abs(pen.to.x - pen.from.x); height: Math.abs(pen.to.y - pen.from.y)
        color: Qt.rgba(pen.roll.c.accent.r, pen.roll.c.accent.g, pen.roll.c.accent.b, 0.12)
        border.width: 1
        border.color: pen.roll.c.accent
    }

    function edgeAt(x, y) {
        const i = roll.noteAt(x, y)
        if (i < 0 || roll.drums || selecting) return false
        const n = roll.work[i]
        return n.len * roll.ppb > 12 && x > (n.t + n.len) * roll.ppb - 7
    }
    function eraseAt(x, y) {
        const i = roll.noteAt(x, y)
        if (i < 0) return
        const w = roll.work.slice()
        w.splice(i, 1)
        roll.work = w
        changed = true
    }
    // A hit on the cell under the pointer, and on every cell of the row between it and the last one painted: a
    // fast drag skips cells between two mouse events, and a painted row should have no gaps
    property real lastPaint: -1
    property int lastPaintKey: -1
    function paintAt(x, y) {
        const t = roll.snapDown(x / roll.ppb), key = roll.keyAt(y)
        if (t >= roll.beats) return
        let from = t, to = t
        if (key === lastPaintKey && lastPaint >= 0) { from = Math.min(t, lastPaint); to = Math.max(t, lastPaint) }
        lastPaint = t
        lastPaintKey = key
        const len = roll.grid
        const add = []
        for (let c = from; c <= to + 1e-6; c += roll.grid) {
            if (!roll.work.some(n => n.key === key && Math.abs(n.t - c) < 1e-6))
                add.push({ t: c, len: len, key: key, vel: 100 })
        }
        if (!add.length) return
        roll.work = roll.work.concat(add)
        roll.lastKey = -1
        roll.hear(key)
        changed = true
    }

    onPressed: m => {
        changed = false
        lastPaint = -1
        lastPaintKey = -1
        roll.lastKey = -1
        roll.work = roll.work.slice()
        const hit = roll.noteAt(m.x, m.y)
        if (m.button === Qt.MiddleButton || (m.button === Qt.LeftButton && (m.modifiers & Qt.ControlModifier))) {
            boxBegin(m.x, m.y)
            return
        }
        if (m.button === Qt.LeftButton && selecting) { selectAt(m.x, m.y, (m.modifiers & Qt.ShiftModifier) !== 0); return }
        // ⌥ click on the empty grid: a chord, selected, which the same drag moves on (moveSel)
        if (m.button === Qt.LeftButton && (m.modifiers & Qt.AltModifier) && hit < 0 && !roll.drums) {
            const i = roll.drawChord(roll.snapDown(m.x / roll.ppb), roll.keyAt(m.y))
            if (i >= 0) moveBegin(i, m.x, m.y)
            return
        }
        if (m.button === Qt.LeftButton && hit >= 0 && roll.sel.indexOf(hit) >= 0) { moveBegin(hit, m.x, m.y); return }
        // Anything else works on single notes, whose indices it changes: the selection goes. A click on the
        // empty grid only lets it go, and draws nothing.
        const repeat = m.button === Qt.LeftButton && hit < 0 && !roll.drums && (m.modifiers & Qt.ShiftModifier)
        if (roll.sel.length) {
            roll.sel = []
            // A repeat goes on: a row drawn after another lets the first go and is selected itself
            if (m.button === Qt.LeftButton && hit < 0 && !repeat) return
        }
        if (repeat) { repeatBegin(m.x, m.y); return }
        if (m.button === Qt.RightButton) { roll.mode = "erase"; eraseAt(m.x, m.y); return }
        if (hit >= 0) {
            roll.active = hit
            const n = roll.work[hit]
            roll.work[hit] = Object.assign({}, n)
            if (edgeAt(m.x, m.y)) roll.mode = "resize"
            else { roll.mode = "move"; roll.grab = m.x / roll.ppb - n.t; roll.hear(n.key, n.fx) }
        } else if (roll.drums) {
            roll.mode = "paint"
            paintAt(m.x, m.y)
        } else {
            const t = roll.snapDown(m.x / roll.ppb)
            if (t >= roll.beats) return
            roll.mode = "draw"
            roll.work.push({ t: t, len: Math.min(roll.lastLen, roll.beats - t), key: roll.keyAt(m.y), vel: 100 })
            roll.active = roll.work.length - 1
            roll.hear(roll.keyAt(m.y))
            changed = true
        }
        canvas.requestPaint()
    }
    onPositionChanged: m => {
        if (roll.mode === "") { hoverEdge = edgeAt(m.x, m.y); return }
        const b = Math.max(0, m.x / roll.ppb)
        if (roll.mode === "box") { boxTo(m.x, m.y); return }
        if (roll.mode === "moveSel") { moveTo(m.x, m.y); return }
        if (roll.mode === "repeat") { repeatTo(m.x); return }
        if (roll.mode === "erase") { eraseAt(m.x, m.y); canvas.requestPaint(); return }
        if (roll.mode === "paint") { paintAt(m.x, m.y); canvas.requestPaint(); return }
        const n = roll.work[roll.active]
        if (!n) return
        if (roll.mode === "draw") {
            // Right makes it longer (to the cell under the pointer), up or down another note
            const end = Math.ceil(b / roll.grid - 1e-6) * roll.grid
            n.len = Math.max(roll.minLen, Math.min(roll.beats, end) - n.t)
            n.key = roll.keyAt(m.y)
            roll.hear(n.key, n.fx)
        } else if (roll.mode === "move") {
            n.t = Math.min(roll.beats - roll.grid, roll.snapNear(b - roll.grab))
            n.key = roll.keyAt(m.y)
            roll.hear(n.key, n.fx)
        } else if (roll.mode === "resize") {
            n.len = Math.max(roll.minLen, roll.snapNear(b) - n.t)
        }
        changed = true
        roll.work = roll.work.slice()
    }
    onReleased: {
        if (roll.mode === "box") { boxEnd(); return }
        if (roll.mode === "repeat") { repeatEnd(); return }
        if (roll.mode === "moveSel" && !changed && narrowTo >= 0) roll.sel = [narrowTo]
        narrowTo = -1
        const n = roll.work[roll.active]
        if (n && (roll.mode === "draw" || roll.mode === "resize")) roll.lastLen = n.len
        if (changed) roll.commit(roll.work)
        roll.mode = ""
        roll.active = -1
    }
    onDoubleClicked: m => {
        if (m.button !== Qt.LeftButton || (m.modifiers & Qt.ControlModifier) || roll.sel.length || selecting) return
        // The first click of the two drew a note or took one: either way the note under the pointer goes
        eraseAt(m.x, m.y)
        roll.commit(roll.work)
        changed = false
    }
    // Over a note the wheel sets its velocity (VelocityWheel), elsewhere it scrolls or zooms
    onWheel: w => { if (!roll.velocity.turn(w.x, w.y, w.angleDelta, w.modifiers)) roll.wheelAt(w.x, w.y, w.angleDelta, w.modifiers) }

    // ---- The Select tool's left press at (x, y), ⇧ held or not: on a note it is picked (⇧: in or out, through the box's
    // click), and the same drag moves the selection; elsewhere a box begins, which a click without ⇧ ends with nothing
    // selected
    function selectAt(x, y, shift) {
        const hit = roll.noteAt(x, y)
        if (shift || hit < 0) { boxBegin(x, y, shift ? "add" : "new"); return }
        if (roll.sel.indexOf(hit) < 0) roll.sel = [hit]
        moveBegin(hit, x, y)
        narrowTo = roll.sel.length > 1 ? hit : -1
    }

    // ---- The box. how: "toggle" (Ctrl, the middle button: a click takes a note in or out, a box replaces the
    // selection), "add" (Select's ⇧: the same, but a box adds to it) or "new" (Select's plain drag: a click selects nothing)
    function boxBegin(x, y, how) {
        roll.mode = "box"
        from = Qt.point(x, y)
        to = from
        base = how === "new" ? [] : roll.sel
        adding = how === "add"
        boxed = false
    }
    function boxTo(x, y) {
        to = Qt.point(x, y)
        if (Math.abs(x - from.x) + Math.abs(y - from.y) > 4) boxed = true
        if (!boxed) return
        const r0 = roll.rowAt(Math.min(from.y, y)), r1 = roll.rowAt(Math.max(from.y, y))
        const keys = roll.rows.slice(r0, r1 + 1).map(r => r.key)
        const inside = Select.inBox(roll.work, Math.max(0, from.x) / roll.ppb, Math.max(0, x) / roll.ppb, keys)
        roll.sel = adding ? Select.union(base, inside) : inside
    }
    function boxEnd() {
        // Not far enough for a box: a click, which takes the note under it in or out
        if (!boxed) {
            const hit = roll.noteAt(from.x, from.y)
            roll.sel = hit >= 0 ? Select.toggle(base, hit) : base
        }
        roll.mode = ""
        boxed = false
    }

    // ---- Dragging a selected note (i, taken at x, y): the others go with it
    function moveBegin(i, x, y) {
        changed = false
        roll.mode = "moveSel"
        roll.active = i
        origin = roll.work.slice()
        rows0 = roll.rows
        pressRow = roll.rowAt(y)
        roll.grab = x / roll.ppb - roll.work[i].t
        roll.lastKey = -1
        roll.hear(roll.work[i].key, roll.work[i].fx)
    }
    // The selected notes after the pointer: the note taken stays under it, snapped to the grid, and all of them go as
    // many rows up or down as the pointer did. At an edge they stay as a whole (select.js shift).
    function moveTo(x, y) {
        const n = origin[roll.active], g = roll.grid
        const t = Math.min(roll.beats - g, roll.snapNear(Math.max(0, x / roll.ppb) - roll.grab))
        const dRow = Math.max(0, Math.min(rows0.length - 1, Math.floor(y / roll.rowH))) - pressRow
        const keyOf = k => {
            const at = rows0.findIndex(r => r.key === k)
            return at >= 0 && at + dRow >= 0 && at + dRow < rows0.length ? rows0[at + dRow].key : null
        }
        const w = Select.shift(origin, roll.sel, t - n.t, keyOf, roll.beats)
        if (!w) return
        roll.work = w
        roll.hear(w[roll.active].key, w[roll.active].fx)
        changed = true
    }
    // Let go: one undo step (onReleased does the same)
    function moveEnd() {
        if (changed) roll.commit(roll.work)
        changed = false
        roll.mode = ""
        roll.active = -1
    }

    // ---- A Shift drag from (x, y): the notes on its row from where it began to where the pointer is, worked out anew
    // from the notes before it at each step, so dragging back takes them off; each new step heard
    function repeatBegin(x, y) {
        roll.mode = "repeat"
        origin = roll.work.slice()
        repeatKey = roll.keyAt(y)
        repeatFrom = x / roll.ppb
        changed = false
        repeatTo(x)
    }
    function repeatTo(x) {
        if (repeatFrom >= roll.beats) return
        const r = Select.repeat(origin, repeatKey, repeatFrom, Math.max(0, x / roll.ppb), roll.grid, roll.beats)
        if (r.sel.length > roll.sel.length) roll.audition(repeatKey, 100, 0)
        roll.work = r.notes
        roll.sel = r.sel
        changed = r.sel.length > 0
    }
    // Let go: one undo step, the new notes left selected
    function repeatEnd() {
        if (changed) roll.commit(roll.work)
        changed = false
        roll.mode = ""
    }
}
