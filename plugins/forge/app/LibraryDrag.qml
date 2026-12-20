import QtQuick
import qs

// A print dragged onto a group's row goes in that group, and in a group's list onto the back arrow out of it (#5455), as a
// room is dragged in Home (RoomDrop). The row stays where it is while its name follows the pointer; the row or link it
// would go to is lit (LibraryRow, LibraryView read target). A marked row takes the marked ones along. Let go anywhere
// else, nothing moves.
Item {
    id: root
    required property QtObject c
    required property var store
    required property var marks             // LibraryMarks
    required property var groups            // GroupActions
    required property ListView list
    required property Item backLink         // the group list's back arrow: out of the group
    property var dragged: []                // the prints on their way
    property string source: ""              // the row's print the drag began on
    property point pointer                  // the window's coordinates
    property string target: ""              // a group's name, or "-" for out of the group
    // Each drag afresh: one whose row went (the library read again under it) never said it ended
    function begin() { dragged = []; target = ""; source = "" }
    function over(p, scenePos) {
        if (!dragged.length) { dragged = marks.count && marks.has(p) ? marks.prints : [p]; source = p.id }
        pointer = scenePos
        look()
    }
    function look() {
        const out = backLink.visible ? backLink.mapFromItem(null, pointer.x, pointer.y) : null
        if (out && out.x >= 0 && out.y >= 0 && out.x < backLink.width && out.y < backLink.height) { target = "-"; return }
        const at = list.mapFromItem(null, pointer.x, pointer.y)
        const i = list.indexAt(at.x + list.contentX, at.y + list.contentY)
        const row = i >= 0 ? store.shown[i] : null
        target = row && row.kind === "group" && dragged.some(p => p.group !== row.name) ? row.name : ""
    }
    function drop() {
        const t = target, ps = dragged
        leave()
        if (t === "-") groups.takeOut(ps)
        else if (t) groups.moveTo(ps, t, false)
    }
    function leave() { dragged = []; target = ""; source = "" }
    // A row made anew under the drag: its handler won't tell the end, so the drag ends here, nothing moved (as Home's rooms)
    function gone(p) { if (source !== "" && p.id === source) leave() }

    // What follows the pointer: the name, or how many
    Rectangle {
        visible: root.dragged.length > 0
        readonly property point at: root.mapFromItem(null, root.pointer.x, root.pointer.y)
        x: at.x + 14; y: at.y - height / 2
        width: Math.min(label.implicitWidth + 28, 320); height: 32; radius: 8
        color: root.c.bg; border.color: root.c.frame
        Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: root.c.sel }
        Text {
            id: label
            x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: root.dragged.length === 1 ? root.dragged[0].name : root.dragged.length + " prints"
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text
        }
    }
}
