import QtQuick
import qs

// Over the message field while files are dragged on it (ClaudeThread): what a drop here does, apart from the page's own
// drop (attach)
Rectangle {
    id: hint
    required property var c
    radius: 10
    color: Qt.rgba(c.solid.r, c.solid.g, c.solid.b, 0.92)
    Row {
        anchors.centerIn: parent
        spacing: 8
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("paperclip")
            font.family: Icons.familyMedium; font.pixelSize: 15
            color: hint.c.primary
        }
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: "Drop to send with your message"
            font.family: hint.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: hint.c.primary
        }
    }
}
