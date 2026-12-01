import QtQuick
import qs
import qs.kit

// The tasks inside a task, on its page (NoteView): a row to open each, a line to add one. The open ones are in an order
// of their own, whatever their dues (lib/inside.py, #4095): a row dragged up or down goes there, as a project's rows
// do (Reorder.qml). The rows change at once, and `cli.py move --before/--after` writes the moved task's place behind
// them (TaskEdits.moveInside, a step for ⌘Z); the next read puts the files' own order back. The done ones stay after
// the open, where they are.
Column {
    id: box
    required property var c
    property var inner: []
    property var states: ({})
    signal openTask(var task)
    signal addInside()
    signal move(var task, var where)        // ["--before", id] or ["--after", id]

    // The rows as moved, until the files are read again
    property var arranged: null
    onInnerChanged: arranged = null
    readonly property var rows: arranged || inner
    readonly property int openCount: rows.filter(t => !t.done).length

    // Dragging: the row's index and the gap it would go in (0 … openCount: never among the done)
    property int from: -1
    property int slot: -1
    readonly property bool dragging: from >= 0
    readonly property int rowHeight: 48
    readonly property real step: rowHeight + list.spacing

    function aim(scenePos) {
        const y = list.mapFromItem(null, scenePos.x, scenePos.y).y
        slot = Math.max(0, Math.min(openCount, Math.round(y / step)))
    }
    function drop() {
        const f = from, s = slot, r = rows
        from = -1; slot = -1
        // The gap just before or after itself: it stays
        if (f < 0 || s < 0 || s === f || s === f + 1) return
        const where = s < openCount ? ["--before", r[s].id] : ["--after", r[openCount - 1].id]
        const moved = r.slice()
        const t = moved.splice(f, 1)[0]
        moved.splice(s > f ? s - 1 : s, 0, t)
        arranged = moved
        move(t, where)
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
            text: box.rows.filter(t => t.done).length + "/" + box.rows.length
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
                model: box.rows
                delegate: Rectangle {
                    id: rowItem
                    required property var modelData
                    required property int index
                    readonly property var st: box.states[modelData.id] || { kind: "", last: "" }
                    width: list.width
                    height: box.rowHeight
                    radius: 8
                    color: hover.hovered || drag.active ? box.c.hover : "transparent"
                    opacity: drag.active ? 0.45 : 1
                    StatusMark {
                        id: mark
                        c: box.c
                        x: 10; anchors.verticalCenter: parent.verticalCenter
                        kind: rowItem.st.kind
                        done: rowItem.modelData.done
                    }
                    NumberChip {
                        id: chip
                        c: box.c
                        anchors.left: mark.right; anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        number: rowItem.modelData.number || 0
                    }
                    Text {
                        anchors.left: chip.visible ? chip.right : mark.right; anchors.leftMargin: 10
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: rowItem.modelData.title
                        elide: Text.ElideRight
                        font.family: box.c.font; font.pixelSize: Theme.size.text
                        font.strikeout: rowItem.modelData.done
                        color: rowItem.modelData.done ? box.c.dim : box.c.text
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: box.openTask(rowItem.modelData) }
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
                            if (active) { box.from = rowItem.index; box.aim(centroid.scenePosition) }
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
