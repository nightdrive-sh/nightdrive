import QtQuick
import qs
import qs.kit

// The tasks inside a task, on its page (NoteView): a row to open each, a line to add one. The open ones are in an order
// of their own, whatever their dues (lib/inside.py, #4095): a row dragged up or down goes there, as a project's rows
// do (Reorder.qml). The rows change at once, and `cli.py move --before/--after` writes the moved task's place behind
// them (TaskEdits.moveInside, a step for ⌘Z); the next read puts the files' own order back. The done ones stay after
// the open, where they are. ↓ ↑ j k pick a row on the page (key, #4165), as the list's rows: ⏎ → l o open it, ↑ from
// the first or Esc lets go, so the page's own keys (⏎ Do task, → the field) are back.
Column {
    id: box
    required property var c
    property var inner: []
    property var states: ({})
    signal openTask(var task)
    signal copyNumber(var task)             // a row's number chip: copied, the row stays shut (#4335)
    signal openNumber(int n)                // a row's Waiting for #N (#4369)
    signal addInside()
    signal doTask(var task)                 // a row's Do task (#4461)
    signal move(var task, var where, var failed)    // ["--before", id] or ["--after", id]; failed() if it wasn't written
    property string owner: ""                // the page's task: each keeps its own pick, so back from one inside finds it
    property Flickable scroller: null       // the page, scrolled to show the picked row

    // The picked row by its task's id, not its place: a drag or a reload keeps it on the same task
    property var picks: ({})
    readonly property string pickedId: picks[owner] || ""
    readonly property int picked: rows.findIndex(t => t.id === pickedId)
    function pickAt(i) {
        const p = Object.assign({}, picks)
        if (i >= 0 && i < rows.length) p[owner] = rows[i].id; else delete p[owner]
        picks = p
        if (i >= 0) Qt.callLater(reveal)
    }
    // The page's keys that move among the rows (TaskKeys, TaskWindow ask first); false when e isn't one of them
    function key(e) {
        // ⇧⏎ on a picked row: its Do task, as ⇧⏎ in the list (#4461)
        if (picked >= 0 && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && e.modifiers === Qt.ShiftModifier) {
            if (canStart(rows[picked])) doTask(rows[picked])
            return true
        }
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier)) return false
        const k = e.key, t = e.text
        if (k === Qt.Key_Down || t === "j") {
            if (!rows.length) return false
            pickAt(Math.min(rows.length - 1, picked + 1))
            return true
        }
        if (picked < 0) return false
        if (k === Qt.Key_Up || t === "k") pickAt(picked - 1)
        else if (k === Qt.Key_Escape) pickAt(-1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || t === "l" || t === "o") openTask(rows[picked])
        else return false
        return true
    }
    // Whether a row's Do task may show: open, nothing at work or starting, no session window, no run waiting for the user
    function canStart(t) {
        const st = states[t.id] || {}
        return !t.done && !st.running && !st.pending && !st.address
               && ["", "effort", "closed", "stopped", "failed", "replied", "done"].indexOf(st.kind || "") >= 0
    }
    function reveal() {
        const row = rowsRepeater.itemAt(picked)
        if (!row || !scroller) return
        const y = row.mapToItem(scroller.contentItem, 0, 0).y, room = 24
        let to = scroller.contentY
        if (y - room < to) to = y - room
        else if (y + row.height + room > to + scroller.height) to = y + row.height + room - scroller.height
        scroller.contentY = Math.max(0, Math.min(to, scroller.contentHeight - scroller.height))
    }

    // The rows as moved, until the files are read again
    property var arranged: null
    onInnerChanged: arranged = null
    readonly property var rows: arranged || inner
    readonly property int openCount: rows.filter(t => !t.done).length

    // Dragging: the row's index and the gap it would go in (0 … openCount: never among the done)
    property int from: -1
    property int slot: -1
    property var dragged: null              // the rows it began in
    readonly property bool dragging: from >= 0
    // Replaced, the dragged row is gone, and Qt may or may not say the drag ended: it ends here, with nothing moved (#4766)
    onRowsChanged: if (dragging && rows !== dragged) cancel()
    function cancel() { from = -1; slot = -1; dragged = null }
    readonly property int rowHeight: 48
    readonly property real step: rowHeight + list.spacing

    function aim(scenePos) {
        const y = list.mapFromItem(null, scenePos.x, scenePos.y).y
        slot = Math.max(0, Math.min(openCount, Math.round(y / step)))
    }
    function drop() {
        const f = from, s = slot, r = rows, same = r === dragged
        cancel()
        if (!same) return
        // The gap just before or after itself: it stays
        if (f < 0 || s < 0 || s === f || s === f + 1) return
        const where = s < openCount ? ["--before", r[s].id] : ["--after", r[openCount - 1].id]
        const moved = r.slice()
        const t = moved.splice(f, 1)[0]
        moved.splice(s > f ? s - 1 : s, 0, t)
        arranged = moved
        // Not written, the next read is the same as the last and sets nothing: the files' order is back here (#4766)
        move(t, where, () => { box.arranged = null })
    }

    spacing: 4
    Row {
        spacing: 10
        bottomPadding: 6
        Text {
            text: "Tasks inside"
            font.family: box.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            color: box.c.title
        }
        Text {
            visible: box.rows.length > 0
            // A done one with an open task inside (Status.children's unsettled, #4403) counts as open
            text: box.rows.filter(t => t.done && !t.unsettled).length + "/" + box.rows.length
            font.family: box.c.font; font.pixelSize: Theme.size.body
            color: box.c.dim
        }
    }
    // An Item round the rows, as a Column places its children itself and the drop line has a place of its own
    Item {
        width: parent.width
        height: list.height
        Column {
            id: list
            width: parent.width
            spacing: 4
            Repeater {
                id: rowsRepeater
                model: box.rows
                // The kit's row ground (AppRow), as the list's: the picked row's colour, its frame while the keys move
                delegate: AppRow {
                    id: rowItem
                    required property var modelData
                    required property int index
                    readonly property var st: box.states[modelData.id] || { kind: "", last: "" }
                    // Done with nothing open inside: struck through. One with an open task inside reads as open,
                    // with its count, as Done's question names that task (#4403)
                    readonly property bool closed: modelData.done && !modelData.unsettled
                    c: box.c
                    width: list.width
                    height: box.rowHeight
                    selected: index === box.picked
                    active: selected
                    marked: drag.active
                    opacity: drag.active ? 0.45 : 1
                    StatusMark {
                        id: mark
                        c: box.c
                        x: 10; anchors.verticalCenter: parent.verticalCenter
                        kind: rowItem.st.kind
                        done: rowItem.closed
                    }
                    NumberChip {
                        id: chip
                        c: box.c
                        anchors.left: mark.right; anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        number: rowItem.modelData.number || 0
                        onCopy: box.copyNumber(rowItem.modelData)
                    }
                    Text {
                        anchors.left: chip.visible ? chip.right : mark.right; anchors.leftMargin: 10
                        anchors.right: go.visible ? go.left : count.visible ? count.left : waits.visible ? waits.left : parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: rowItem.modelData.title
                        elide: Text.ElideRight
                        font.family: box.c.font; font.pixelSize: Theme.size.text
                        font.strikeout: rowItem.closed
                        color: rowItem.closed ? box.c.dim : box.c.text
                    }
                    // Its own tasks inside, while one is open in a done one: 1/2
                    Text {
                        id: count
                        visible: !!rowItem.modelData.unsettled
                        anchors.right: waits.visible ? waits.left : parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: visible ? rowItem.modelData.inner.done + "/" + rowItem.modelData.inner.total : ""
                        font.family: box.c.font; font.pixelSize: Theme.size.body
                        color: box.c.dim
                    }
                    // Ready but waiting for other tasks done first (#4369), at the row's end
                    WaitsFor {
                        id: waits
                        c: box.c
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        numbers: rowItem.st.kind === "waits" ? rowItem.st.waitsFor : []
                        onOpen: n => box.openNumber(n)
                    }
                    // Do task (Continue with a session) at the row's end, while the pointer is on the row or it is picked;
                    // the row's own HoverHandler, as their ancestor, stays hovered over the button (#4401)
                    HoverHandler { id: rowHover }
                    alsoHovered: rowHover.hovered
                    AppButton {
                        id: go
                        visible: (rowItem.hovered || rowItem.selected) && !box.dragging && box.canStart(rowItem.modelData)
                        c: box.c
                        quiet: true
                        anchors.right: parent.right; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: "play"
                        label: rowItem.modelData.session ? "Continue" : "Do task"
                        tip: (rowItem.modelData.session ? "Continue its session" : "Start its run") + ", without opening it"
                        keys: rowItem.selected ? "⇧⏎" : ""
                        onClicked: box.doTask(rowItem.modelData)
                    }
                    // A tap on Do task is the button's alone (#4485): the kit button's TapHandler only watches the
                    // press, so this one saw the same click and opened the task inside, as TaskLine's did (#4065).
                    // Whether it was on the button is taken at the press: by the release the button has started the
                    // run and hidden itself (the row is starting), so it would no longer be there to hit
                    TapHandler {
                        id: rowTap
                        property bool onGo: false
                        onPressedChanged: if (pressed) onGo = go.visible && go.contains(go.mapFromItem(rowTap.parent, point.pressPosition))
                        onTapped: if (!onGo) box.openTask(rowItem.modelData)
                    }
                    // With the mouse or touchpad, as the list's rows (TaskLine): a touch screen's drag scrolls the page.
                    // The page (a Flickable) mustn't take the drag over once it has started
                    DragHandler {
                        id: drag
                        target: null
                        enabled: !rowItem.modelData.done && box.openCount > 1
                        xAxis.enabled: false
                        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                        grabPermissions: PointerHandler.TakeOverForbidden
                        cursorShape: Qt.ClosedHandCursor
                        onActiveChanged: {
                            if (active) { box.dragged = box.rows; box.from = rowItem.index; box.aim(centroid.scenePosition) }
                            else box.drop()
                        }
                        onCentroidChanged: if (active) box.aim(centroid.scenePosition)
                    }
                }
            }
        }
        // The line where it would go, in the gap between two rows
        Rectangle {
            visible: box.dragging && box.slot >= 0 && box.slot !== box.from && box.slot !== box.from + 1
            x: 10; width: list.width - 20
            y: box.slot * box.step - list.spacing / 2 - 1
            height: 2; radius: 1
            color: box.c.accent
        }
    }
    Text {
        topPadding: 6
        leftPadding: 12
        text: "+  Add a task inside (⇧N)"
        font.family: box.c.font; font.pixelSize: Theme.size.body
        color: addHover.hovered ? box.c.accent : box.c.dim
        HoverHandler { id: addHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: box.addInside() }
    }
}
