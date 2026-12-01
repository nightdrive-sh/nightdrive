import QtQuick
import qs
import qs.kit

// A button on a draft (DraftLayer.qml): a glyph, with a label on the draft's own (Accept, Reject) and without one in
// the margin beside a line. A MouseArea rather than the kit's buttons' TapHandler: it lies over the editor, whose own
// tap (the cursor to the text's end) would take the same click as well.
Rectangle {
    id: root
    required property QtObject c
    property string glyph
    property string label: ""
    property bool strong: false
    property color tint: c.primary
    property string tip: ""
    property string keys: ""
    signal clicked()

    implicitWidth: label ? row.implicitWidth + 18 : 22
    implicitHeight: 22
    radius: label ? height / 2 : 6
    color: strong ? Qt.rgba(tint.r, tint.g, tint.b, mouse.containsMouse ? 0.42 : 0.28)
         : mouse.containsMouse ? c.hover : label ? c.raised : "transparent"
    border.width: label && !strong ? 1 : 0
    border.color: c.line
    z: mouse.containsMouse ? 2 : 0

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 5
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.glyph); font.family: Icons.family; font.pixelSize: 12
            color: root.strong || mouse.containsMouse ? root.c.title : root.tint
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.label !== ""
            text: root.label
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            color: root.strong || mouse.containsMouse ? root.c.title : root.c.text
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
    Tip {
        y: parent.height + 6
        c: root.c; text: root.tip; keys: root.keys; hovered: mouse.containsMouse
    }
}
