import QtQuick
import qs
import qs.kit

// A device in the sidebar, and at its end who has it: Free is here for your actions, else its owner's name.
AppNavRow {
    id: root
    required property var device
    property string where: "off"
    property string owner: ""
    glyph: device.icon
    label: device.name
    countInset: mark.width + 8
    Row {
        id: mark
        anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
        spacing: 7
        Rectangle {
            width: 7; height: 7; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: ({ held: root.c.ok, waiting: root.c.ok, owner: Theme.caution })[root.where] || root.c.faint
        }
        Text {
            textFormat: Text.PlainText
            text: ({ held: "Free", waiting: "Free", owner: root.owner, absent: "Away" })[root.where] || "Off"
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.dim
        }
    }
}
