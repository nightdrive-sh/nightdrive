import QtQuick
import qs
import qs.kit

// A section's name over its blocks, with a chevron that says whether it is open; ⏎ or a click folds it
AppRow {
    id: root
    property string title
    property string count: ""            // how many blocks it hides while it is closed
    property bool open: true
    signal pressed()
    signal clicked()
    signal menuAsked(point at)
    implicitHeight: 34
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: e => { root.clicked(); root.menuAsked(e.scenePosition) } }
    TapHandler { onTapped: { root.clicked(); root.pressed() } }
    Text {
        id: name
        x: root.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(implicitWidth, root.width - x - 70)
        textFormat: Text.PlainText
        text: root.title
        elide: Text.ElideRight
        color: root.c.title
        font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
    }
    Text {
        anchors.left: name.right; anchors.leftMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(root.open ? "chevron-down" : "chevron-right")
        font.family: Icons.familyLight; font.pixelSize: 14
        color: root.c.faint
    }
    Text {
        anchors.right: parent.right; anchors.rightMargin: root.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: root.count
        color: root.c.faint
        font.family: root.c.font; font.pixelSize: Theme.size.small
    }
}
