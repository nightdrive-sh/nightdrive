import QtQuick
import qs

// "Working" with a turning mark, while Claude's turn runs (ClaudeThread's last line, #4005): the glyph and colour of
// Tasks' working mark (its StatusMark). One line in a window, so an animation of its own; it turns only while shown,
// and not while the window is hidden (closing Tasks only hides it, #3967).
Row {
    id: root
    required property var c
    property string label: "Working"
    spacing: 8

    Item {
        width: 22; height: 22
        anchors.verticalCenter: parent.verticalCenter
        Text {
            id: mark
            textFormat: Text.PlainText
            anchors.centerIn: parent
            text: Icons.g("loader-circle")
            font.family: Icons.familyLight
            font.pixelSize: 17
            color: root.c.primary
            RotationAnimation on rotation {
                running: root.visible && root.Window.visibility !== Window.Hidden
                from: 0; to: 360; duration: 1000; loops: Animation.Infinite
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        anchors.verticalCenter: parent.verticalCenter
        text: root.label
        font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
        color: root.c.primary
    }
}
