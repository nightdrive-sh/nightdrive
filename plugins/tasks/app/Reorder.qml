import QtQuick

// A task moved in its project or in Today (#3874, as the old window's Reorder, #3507): ⌥↑ ⌥↓ the picked one, or a row
// dragged to another place (TaskLine's DragHandler). Tasks with a due go by it (Status.byDue, Jari 29.11.), so a task
// moves only among those due at the same time as it, the same day without a time or the same day and time (#3941),
// and those without a due among each other: a move never changes a due. Upcoming and the search stay by date.
// The rows change at once (the window's arranged), and `cli.py move` writes the new place behind them (lib/order.py:
// the moved task's file alone). The moves queue in Cli one after another, so ⌥↓ held down ends where the rows show
// it, and the window's reads wait until the last is written. Each move is one step of ⌘Z, with no toast: the move
// itself is what the user sees.
// It goes in the ListView's content (parent), so the drop line is placed in the rows' own coordinates and scrolls with
// them.
Item {
    id: root
    required property ListView view
    required property var app           // the window: shown, current, view, arrange(), load()
    required property var cli
    required property var toast
    required property var undos
    required property var c
    property int pending: 0
    readonly property bool busy: pending > 0

    parent: view.contentItem
    width: view.width
    height: 0
    z: 2

    // The rows a task moves among: the same due ("" for none), in a project or Today; those rows are side by side
    readonly property bool ordered: app.view.kind === "list" || app.view.kind === "today"
    function group(i) { return app.shown[i].due || "" }
    // Not an inner task open under its own in Today (#4120): it goes with it, and moves on that task's page
    function movable(i) { return ordered && i >= 0 && i < app.shown.length && !app.shown[i].depth }
    function together(i, j) { return movable(i) && movable(j) && group(i) === group(j) }
    // The first and the last index of the rows the one at `i` moves among
    function span(i) {
        let lo = i, hi = i
        while (together(i, lo - 1)) lo--
        while (together(i, hi + 1)) hi++
        return { lo: lo, hi: hi }
    }
    function refused(i) { toast.show("Tasks are moved in their project or in Today: this view goes by date") }

    // ⌥↑ (-1) ⌥↓ (+1): the picked task one place up or down among those due when it is; at their end it stays
    function step(d) {
        const from = app.current, to = from + d
        if (from < 0) return                // none picked (#4156)
        if (!movable(from)) { refused(from); return }
        if (!together(from, to)) return
        const id = app.shown[from].id
        send(d < 0 ? ["--before", app.shown[to].id] : ["--after", app.shown[to].id], id, from, to)
    }

    // The rows with the one at `from` now at `to`, picked, before the files say so; then cli.py writes it
    function send(where, id, from, to) {
        const rows = app.shown.slice()
        const moved = rows.splice(from, 1)[0]
        rows.splice(to, 0, moved)
        app.arrange(rows, to)
        pending++
        cli.run(["move", "--json"].concat(where).concat(["--", id]), (d, err) => {
            pending--
            if (d) undos.push({ sid: d.undo, id: d.id, list: "" }, "")
            else toast.show(err, { danger: true })
            if (!pending) app.load()
        })
    }

    // Dragging: the row's index, the gap it would go in (lo … hi + 1 of its span), and where the pointer is in the view
    property int from: -1
    property var range: ({ lo: 0, hi: -1 })
    property int slot: -1
    property real pointerY: 0
    readonly property bool dragging: from >= 0

    function start(index) {
        if (!movable(index)) { refused(index); return }
        from = index
        range = span(index)
        app.moveTo(index)
    }
    function over(scenePos) {
        if (!dragging) return
        pointerY = view.mapFromItem(null, scenePos.x, scenePos.y).y
        aim()
    }
    // The gap nearest the pointer: above a row's middle, the gap before it; never out of the rows due when it is
    function aim() {
        const y = pointerY + view.contentY
        const i = view.indexAt(view.width / 2, y)
        let s
        if (i < 0) s = y < view.originY + 40 ? 0 : app.shown.length
        else {
            const item = view.itemAtIndex(i)
            s = item && y > item.y + item.height / 2 ? i + 1 : i
        }
        slot = Math.max(range.lo, Math.min(range.hi + 1, s))
    }
    // The drag went out of the window (TaskLine: a line of text for another app): the rows stay as they were
    function cancel() { from = -1; slot = -1 }
    function end() {
        if (!dragging) return
        const f = from, s = slot, rows = app.shown, hi = range.hi
        from = -1; slot = -1
        // The gap just before or after itself: it stays
        if (s < 0 || s === f || s === f + 1) return
        // Past the last of its span, after that one: the row below is another due's
        send(s <= hi ? ["--before", rows[s].id] : ["--after", rows[hi].id], rows[f].id, f, s > f ? s - 1 : s)
    }

    // Near the view's top or bottom edge, the rows scroll under the dragged one
    readonly property int edge: 40
    Timer {
        interval: 16; repeat: true
        running: root.dragging && (root.pointerY < root.edge || root.pointerY > root.view.height - root.edge)
        onTriggered: {
            const v = root.view
            const speed = root.pointerY < root.edge ? -(root.edge - root.pointerY) : root.pointerY - (v.height - root.edge)
            const top = v.originY - v.topMargin
            const end = Math.max(top, v.originY + v.contentHeight + v.bottomMargin - v.height)
            v.contentY = Math.max(top, Math.min(end, v.contentY + speed / 3))
            root.aim()
        }
    }

    // The line where it would go, between two rows: under the row before the gap, or over the first of the span (under
    // its day's heading, as the row after the span may have one of its own)
    Rectangle {
        visible: root.dragging && root.slot >= 0 && root.slot !== root.from && root.slot !== root.from + 1
        readonly property bool atTop: root.slot <= root.range.lo
        readonly property var row: root.view.itemAtIndex(atTop ? root.slot : root.slot - 1)
        x: 20; width: root.view.width - 40
        height: 2; radius: 1
        y: !row ? 0 : atTop ? row.y - 1 : row.y + row.height - 1
        color: root.c.accent
    }
}
