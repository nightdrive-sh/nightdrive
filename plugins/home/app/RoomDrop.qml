import QtQuick
import qs
import "RoomOrder.js" as Order

// A room dragged to another place in the sidebar (#5085), as Files' places are: the row stays while a copy of it follows
// the pointer (RoomRow), and the line here shows where it would go (RoomOrder.js). Let go outside the sidebar, or where
// it is already, it stays.
Item {
    id: root
    required property QtObject c
    required property Item sidebar        // the AppSidebar: the rows' part of it, and its scrolling
    required property var rows            // () => RoomOrder.js's rows as they are now, in this item's coordinates
    // The store's rooms. Read again under the drag (a change of Claude's, or another computer's) they make the rows anew,
    // and a row gone says nothing more (RoomRow), so the drag ends here, with nothing moved
    required property var rooms
    onRoomsChanged: leave()
    property string dragged: ""           // the dragged room's id
    property string name
    property point pointer                // the window's coordinates
    property var target: null
    signal moved(string id, int to, string group)

    function over(room, scenePos) {
        dragged = room.id; name = room.name; pointer = scenePos
        look()
    }
    function look() {
        const p = mapFromItem(null, pointer.x, pointer.y), all = rows()
        if (dragged === "" || !all.length || p.x < 0 || p.x >= width) { target = null; return }
        // A row scrolled out of sight takes nothing. Under the last one all is free space, also the foot's when the rows
        // fill the sidebar
        const y = mapFromItem(null, sidebar.clampToRows(pointer)).y
        target = Order.at(p.y > y && y >= all[all.length - 1].bottom ? p.y : y, all, dragged)
    }
    // What the line showed is what happens, so the place isn't looked for again
    function drop() {
        const t = target, id = dragged
        leave()
        if (t) moved(id, t.to, t.group)
    }
    function leave() { dragged = ""; target = null }
    // The wheel moved the rows under the drag
    readonly property real scrolledTo: sidebar.scrolledTo
    onScrolledToChanged: if (dragged !== "") Qt.callLater(look)

    // The line from a ring at its start, as in Files
    Item {
        visible: root.target !== null
        x: root.c.compact ? 12 : 18; width: parent.width - 2 * x; height: 2
        y: visible ? root.target.line : 0
        Rectangle { x: 7; width: parent.width - 7; height: 2; radius: 1; color: root.c.accent }
        Rectangle {
            width: 8; height: 8; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: "transparent"; border.width: 2; border.color: root.c.accent
        }
    }

    // What follows the pointer: over the line, and in from its start, so the line never crosses the name
    Rectangle {
        visible: root.dragged !== ""
        x: root.c.compact ? 32 : 38
        width: Math.min(label.implicitWidth + 28, root.width - x - 14); height: 32; radius: 8
        y: root.mapFromItem(null, root.pointer.x, root.pointer.y).y - height / 2
        color: root.c.bg; border.color: root.c.frame
        Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: root.c.sel }
        Text {
            id: label
            x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: root.name; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text
        }
    }
}
