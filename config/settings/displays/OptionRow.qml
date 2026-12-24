import QtQuick
import qs
import qs.kit

// One choice in the picked screen's panel (a resolution, a scale, a rate), under its section's name when it is the
// section's first: its words, a quieter note at the right, and a check on the one in use, whose place the others keep.
Item {
    id: root
    required property QtObject c
    required property var option            // ScreenSettings' options
    property string heading: ""
    property bool selected: false
    property bool active: false
    signal clicked()
    implicitHeight: ground.y + ground.height

    Text {
        id: head
        visible: root.heading !== ""
        x: root.c.rowPad; y: 18
        text: root.heading
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
    }
    AppRow {
        id: ground
        c: root.c
        y: head.visible ? head.y + head.height + 6 : 0
        width: root.width
        height: 32
        selected: root.selected
        active: root.active
        TapHandler { onTapped: root.clicked() }
        Text {
            anchors { left: parent.left; leftMargin: root.c.rowPad; right: note.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: root.option.label
            color: root.option.on ? root.c.title : root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        Text {
            id: note
            anchors { right: check.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            text: root.option.note
            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Text {
            id: check
            anchors { right: parent.right; rightMargin: root.c.rowPad; verticalCenter: parent.verticalCenter }
            width: 13
            text: root.option.on ? Icons.g("check") : ""
            font.family: Icons.family; font.pixelSize: 13; color: root.c.accent
        }
    }
}
