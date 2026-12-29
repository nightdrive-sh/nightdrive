import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar's foot: how Photos Cloud stands, in two lines, and a thin bar while it works. A click shows the rest (CloudPanel).
// Another over it is iCloud's (ICloudWords.row), while it fetches or needs the user; line: whether it is parted from what is over it
ColumnLayout {
    id: root
    required property QtObject c
    required property var state             // CloudWords.state
    property bool line: true
    signal clicked()
    visible: state !== null
    spacing: 0
    readonly property color tone: !state ? c.dim : state.tone === "bad" ? c.danger : state.tone === "warn" ? Theme.caution : c.dim

    Rectangle { visible: root.line; Layout.fillWidth: true; Layout.preferredHeight: 1; color: root.c.divider }
    Rectangle {
        Layout.fillWidth: true
        Layout.topMargin: root.line ? 8 : 0
        Layout.leftMargin: root.c.compact ? 8 : 14
        Layout.rightMargin: root.c.compact ? 8 : 14
        implicitHeight: 48
        radius: 8
        color: hover.hovered && !root.c.pointerAway ? root.c.hover : "transparent"
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.clicked() }
        Text {
            id: glyph
            x: 12; anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g(root.state ? root.state.glyph : "cloud"); font.family: Icons.familyLight; font.pixelSize: 16
            color: root.tone
        }
        Column {
            anchors { left: glyph.right; leftMargin: 12; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 2
            Text {
                width: parent.width; elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.state ? root.state.title : ""
                font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                visible: text !== ""
                textFormat: Text.PlainText
                text: root.state ? root.state.note : ""
                font.family: root.c.font; font.pixelSize: Theme.size.caption; color: root.c.dim
            }
        }
        AppProgress {
            visible: !!root.state && root.state.part !== undefined
            anchors { left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 10; bottom: parent.bottom }
            implicitHeight: 2
            c: root.c
            busy: visible && root.state.part < 0
            value: visible ? root.state.part : 0
        }
    }
}
