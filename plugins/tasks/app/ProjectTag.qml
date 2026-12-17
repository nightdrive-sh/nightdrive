import QtQuick
import qs

// A project named where tasks of several meet (Today, Needs you, Upcoming, a task's page; #3882): its own icon in its
// own colour, then its name. A project without them has the plain folder in the text's colour, as the sidebar does.
Row {
    id: tag
    required property var c
    property string name: ""
    property var look: ({})           // { icon, color } of the list (cli.py lists_json, lib/look.py)
    property int size: Theme.size.body
    property color textColor: c.dim
    spacing: 6
    visible: name !== ""

    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(tag.look.icon || "folder")
        font.family: Icons.family; font.pixelSize: tag.size
        color: tag.look.color || tag.textColor
    }
    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: tag.name
        font.family: tag.c.font; font.pixelSize: tag.size; font.weight: Theme.weight.medium
        color: tag.textColor
    }
}
