import QtQuick
import qs

// "Offline" in a page header's right, quiet, while Reader's last fetch reached no feed (#5580): the stories kept read
// as ever, and the fetch goes on by itself once there is a network (Store.qml's minute), so it is a note, not an error
Row {
    id: mark
    required property QtObject c
    spacing: 6
    rightPadding: 8         // apart from the buttons beside it
    height: 30
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g("cloud-off"); font.family: Icons.family; font.pixelSize: 13
        color: mark.c.dim
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: "Offline"
        font.family: mark.c.font; font.pixelSize: Theme.size.small
        color: mark.c.dim
    }
}
