import QtQuick
import qs
import "Status.js" as Status

// A task in a list: a thick row with room around it. Its status mark (StatusMark), the title, the number after it
// (a click copies it), and under them when it's due, then Claude's last line or the note's first (Status.subline); a
// task with tasks in it says how many are done; a high priority has a flag. A click opens its page.
Item {
    id: line
    required property var c
    required property var task
    required property var st          // Status.state
    property var inner: ({ total: 0, done: 0 })
    property bool selected: false
    property bool showList: false     // a view that mixes projects names the task's
    property var mover: null          // Reorder: in a project, a row without a due is dragged to another place
    property int row: -1              // its index in the list, for the mover
    signal opened()
    signal picked()

    // Two lines when there is something to say under the title, else one: a list of bare titles stays light
    readonly property bool twoLines: Status.subline(task, st) !== "" || st.kind !== "" || showList || inner.total > 0
                                     || !!task.due_label
    implicitHeight: twoLines ? 80 : 58

    Rectangle {
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 16
        anchors.topMargin: 3; anchors.bottomMargin: 3
        radius: line.c.radius
        color: line.selected ? line.c.sel : hover.hovered ? line.c.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 90 } }
    }

    StatusMark {
        id: mark
        c: line.c
        x: 36; y: 16               // 2 px over the title's centre: the ring sits with its letters' bodies
        kind: line.st.kind
        done: line.task.done
    }

    Row {
        id: top
        anchors.left: mark.right; anchors.leftMargin: 12
        anchors.right: flag.visible ? flag.left : parent.right; anchors.rightMargin: flag.visible ? 16 : 40
        y: 18
        spacing: 10
        // The title first, the number after it: the title is what a row is read by, and it elides before the
        // number, so the number stays in sight to copy
        Text {
            width: Math.min(implicitWidth, top.width - (chip.visible ? chip.width + top.spacing : 0))
            anchors.verticalCenter: parent.verticalCenter
            text: line.task.title
            elide: Text.ElideRight
            font.family: line.c.font
            font.pixelSize: 15
            font.weight: Font.Medium
            font.strikeout: line.task.done
            color: line.task.done ? line.c.dim : line.c.title
        }
        NumberChip {
            id: chip
            c: line.c
            number: line.task.number || 0
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    // A high priority's flag at the row's end (DuePanel, !)
    Text {
        id: flag
        visible: line.task.priority === "high" && !line.task.done
        anchors.right: parent.right; anchors.rightMargin: 40
        anchors.verticalCenter: top.verticalCenter
        text: Icons.g("flag")
        font.family: Icons.familyLight; font.pixelSize: 14
        color: line.c.accent
    }

    Row {
        anchors.left: top.left
        anchors.right: parent.right; anchors.rightMargin: 40
        anchors.top: top.bottom; anchors.topMargin: 9
        spacing: 10
        // When it's due first, under the title (Jari, #3875): read with the title, not at the far end of a wide row
        Text {
            id: due
            visible: text !== ""
            text: line.task.due_label || ""
            font.family: line.c.font; font.pixelSize: 13; font.weight: Font.Medium
            color: line.task.overdue ? line.c.danger : line.c.dim
        }
        Text {
            visible: due.visible && (what.visible || rest.text !== "")
            text: "·"
            font.family: line.c.font; font.pixelSize: 13
            color: line.c.faint
        }
        Text {
            id: what
            visible: text !== ""
            text: [line.st.kind && line.st.kind !== "closed" ? Status.label(line.st.kind) : "",
                   line.showList ? line.task.list : "",
                   line.inner.total ? line.inner.done + "/" + line.inner.total : ""].filter(x => x).join("  ·  ")
            font.family: line.c.font; font.pixelSize: 13; font.weight: Font.Medium
            color: line.st.kind === "asking" ? line.c.danger : line.st.kind === "permission" ? line.c.warning
                 : line.st.kind && line.st.kind !== "closed" ? line.c.primary : line.c.dim
        }
        Text {
            id: rest
            width: Math.max(0, parent.width - (what.visible ? what.width + parent.spacing : 0)
                                            - (due.visible ? due.width + 2 * parent.spacing + 6 : 0))
            text: Status.subline(line.task, line.st)
            elide: Text.ElideRight
            maximumLineCount: 1
            font.family: line.c.font; font.pixelSize: 13
            color: line.c.dim
        }
    }

    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: line.opened() }
    // Up or down only, with the mouse or touchpad: a touch screen's drag scrolls the list. The list mustn't take the
    // drag over once it has started (as the old window's rows)
    DragHandler {
        target: null
        enabled: line.mover !== null && line.mover.movable(line.row)
        xAxis.enabled: false
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        grabPermissions: PointerHandler.TakeOverForbidden
        cursorShape: Qt.ClosedHandCursor
        onActiveChanged: {
            line.opacity = active ? 0.45 : 1
            if (active) line.mover.start(line.row); else line.mover.end()
        }
        onCentroidChanged: if (active) line.mover.over(centroid.scenePosition)
    }
}
