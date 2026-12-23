import QtQuick
import Quickshell

// "+N" after the bottom bar's last chip (#5836): the sessions that have no room there even as icons (SessionsFit.js).
// A click opens the launcher's Sessions, which lists them all, the running ones first. As the quick tasks' own +N.
Rectangle {
    id: more
    property int count: 0
    visible: count > 0
    radius: 6
    color: area.containsMouse ? Theme.hover : "transparent"
    Text {
        anchors.centerIn: parent
        text: "+" + more.count
        color: area.containsMouse ? Theme.text : Theme.dim
        font { family: Theme.font; pixelSize: Theme.size.small }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: Quickshell.execDetached(["qs", "ipc", "call", "launcher", "openLevel", "sessions"])
    }
}
