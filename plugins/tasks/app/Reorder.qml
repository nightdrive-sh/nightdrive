import QtQuick
import qs.kit

// A task moved in its project or in Today (#3874, as the old window's Reorder, #3507): ⌥↑ ⌥↓ the picked one, or a row
// dragged to another place (TaskLine's DragHandler). Tasks with a due go by it (Status.byDue, Jari 29.11.), so a task
// moves only among those due at the same time as it, the same day without a time or the same day and time (#3941),
// and those without a due among each other: a move never changes a due. Upcoming and the search stay by date.
// The rows change at once (the window's arranged), and `cli.py move` writes the new place behind them (lib/order.py:
// the moved task's file alone). The moves queue in Cli one after another, so ⌥↓ held down ends where the rows show
// it, and the window's reads wait until the last is written. Each move is one step of ⌘Z, with no toast: the move
// itself is what the user sees. A marked row dragged moves the marked ones together (sendMarked, #4857).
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
    property int returned: 0            // moves whose command has returned: a read begun before one has the old order (Reads)
    property int patience: 30000
    // A move that never returns would hold the window's reads for good (#4642): given up, the rows show as the files are
    Timer { id: giveUp; interval: root.patience; onTriggered: if (root.busy) { root.pending = 0; root.app.load() } }

    // A move being written holds the reads, the page's tasks inside too (TaskEdits.moveInside): begin, and settle once its
    // command has returned
    function begin() { pending++; giveUp.restart() }
    function settle() {
        pending = Math.max(0, pending - 1)
        returned++
        if (!pending) app.load()
    }

    parent: view.contentItem
    width: view.width
    height: 0
    z: 2

    // The rows a task moves among: the same due ("" for none), in a project or Today; those rows are side by side
    readonly property bool ordered: app.view.kind === "list" || app.view.kind === "today"
    function group(i) { return app.shown[i].due || "" }
    // Not an inner task open under its own (#4120, #4175): it goes with it, and moves on that task's page
    function movable(i) { return ordered && i >= 0 && i < app.shown.length && !app.shown[i].depth }
    function together(i, j) { return movable(i) && movable(j) && group(i) === group(j) }
    // The next row of its own up (-1) or down (+1) from `i`, past the inner tasks open under one (#4175)
    function near(i, d) {
        let j = i + d
        while (j >= 0 && j < app.shown.length && app.shown[j].depth) j += d
        return j
    }
    // The first and the last index of the rows the one at `i` moves among
    function span(i) {
        let lo = i, hi = i
        while (together(i, near(lo, -1))) lo = near(lo, -1)
        while (together(i, near(hi, 1))) hi = near(hi, 1)
        return { lo: lo, hi: hi }
    }
    // A row and the inner tasks open under it: they move together
    function blockEnd(rows, i) {
        let j = i + 1
        while (j < rows.length && rows[j].depth) j++
        return j
    }
    function refused() { toast.show("Tasks are moved in their project or in Today: this view goes by date") }

    // ⌥↑ (-1) ⌥↓ (+1): the picked task one place up or down among those due when it is; at their end it stays
    function step(d) {
        const from = app.current
        let to
        if (from < 0) return                // none picked (#4156)
        if (!movable(from)) { refused(); return }
        to = near(from, d)
        if (!together(from, to)) return
        const id = app.shown[from].id
        // It and the row it passes slide into their places (#5162); a drag's drop doesn't, it is there already
        slide.move(id, () => send(d < 0 ? ["--before", app.shown[to].id] : ["--after", app.shown[to].id], id, from))
    }
    ListSlide { id: slide; rows: root.view.contentItem; layout: () => root.view.forceLayout(); key: item => item.task ? item.task.id : undefined }

    // The rows with the one at `from` (and those open under it) before or after the other, picked, before the files say
    // so; then cli.py writes it
    function send(where, id, from) {
        const rows = app.shown.slice()
        const moved = rows.splice(from, blockEnd(rows, from) - from)
        let at = rows.findIndex(r => r.id === where[1])
        if (where[0] === "--after") at = blockEnd(rows, at)
        rows.splice.apply(rows, [at, 0].concat(moved))
        app.arrange(rows, at)
        begin()
        cli.run(["move", "--json"].concat(where).concat(["--", id]), (d, err) => {
            if (d) undos.push({ sid: d.undo, id: d.id, list: "" }, "")
            else toast.show(err, { danger: true })
            settle()
        })
    }

    // The marked rows (each with those open under it) into the gap t, in the list's order, the dragged one at f among
    // them (#4857). They move only all together: among the rows due when the dragged one is (lo … hi), as one row does,
    // so a move never changes a due; an inner task open under a row that isn't marked moves on its page. The first goes
    // before the first row after the gap that stays, or after the last before it, and each next one after the one
    // before it: Cli runs them one after another, so each is written beside the last. One ⌘Z step puts them all back
    function sendMarked(rows, f, t, lo, hi) {
        const marked = i => app.marks.has(rows[i])
        const tops = []
        for (let i = 0; i < rows.length; i++) {
            if (!marked(i)) continue
            if (!rows[i].depth) { tops.push(i); continue }
            let up = i
            while (up > 0 && rows[up].depth) up--
            if (!marked(up)) { toast.show("A marked task inside another moves on that task's page: let it go, or drag it alone"); return }
        }
        if (tops.some(i => i < lo || i > hi)) {
            toast.show("The marked tasks move together only among those due when the dragged one is: Upcoming, or a due, moves the others")
            return
        }
        let where = null
        for (let j = t; j <= hi && !where; j = near(j, 1)) if (!marked(j)) where = ["--before", rows[j].id]
        for (let j = near(t, -1); j >= lo && !where; j = near(j, -1)) if (!marked(j)) where = ["--after", rows[j].id]
        if (!where) return                  // every row of its span is marked: no other place to go
        // The rows as they will be, before the files say so; none changed, nothing is written
        const moved = [], rest = []
        for (let i = 0; i < rows.length; i = blockEnd(rows, i)) {
            const block = rows.slice(i, blockEnd(rows, i))
            if (marked(i)) moved.push(block); else rest.push(block)
        }
        let at = rest.findIndex(b => b[0].id === where[1])
        if (where[0] === "--after") at++
        const blocks = rest.slice(0, at).concat(moved, rest.slice(at))
        const after = [].concat.apply([], blocks)
        if (after.every((r, i) => r.id === rows[i].id)) return
        app.arrange(after, after.indexOf(rows[f]))
        const ids = moved.map(b => b[0].id), sids = []
        let left = ids.length, failed = ""
        ids.forEach((id, k) => {
            begin()
            cli.run(["move", "--json"].concat(k ? ["--after", ids[k - 1]] : where).concat(["--", id]), (d, err) => {
                if (d) sids.push(d.undo)
                else failed = failed || err
                if (!--left) {
                    if (sids.length) undos.push({ sid: sids[0], sids: sids, id: "", list: "" }, "")
                    if (failed) toast.show(failed, { danger: true })
                }
                settle()
            })
        })
    }

    // Dragging: the row's index, the gap it would go in (lo … hi + 1 of its span), and where the pointer is in the view
    property int from: -1
    property var dragged: null          // the rows it began in
    property var range: ({ lo: 0, hi: -1 })
    property int slot: -1
    property real pointerY: 0
    readonly property bool dragging: from >= 0

    function start(index) {
        if (!movable(index)) { refused(); return }
        from = index
        dragged = app.shown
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
    // The drag went out of the window (TaskLine: a line of text for another app), or its rows were replaced (TaskList):
    // the rows stay as they were
    function cancel() { from = -1; slot = -1; dragged = null }
    function end() {
        if (!dragging) return
        const f = from, s = slot, rows = app.shown, hi = range.hi, same = rows === dragged
        cancel()
        // Other rows than it began in: the places are others' now, and it was their change that ended it, not the user (#4766)
        if (s < 0 || !same) return
        // A gap among the tasks open under a row is the gap after them (#4175)
        let t = s
        while (t < rows.length && rows[t].depth) t++
        // A marked row dragged takes the other marked ones along (#4857)
        if (app.marks && app.marks.count > 1 && app.marks.has(rows[f])) { sendMarked(rows, f, t, range.lo, hi); return }
        // The gap just before or after itself: it stays
        if (t === f || t === blockEnd(rows, f)) return
        // Past the last of its span, after that one: the row below is another due's
        send(t <= hi ? ["--before", rows[t].id] : ["--after", rows[hi].id], rows[f].id, f)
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
