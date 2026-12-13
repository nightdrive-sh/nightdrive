import QtQuick
import qs.kit
import "Colours.js" as Colours

// A light's colour now as a dot that opens its colours; off, only its ring
Item {
    id: root
    required property QtObject c
    property var light: null
    signal clicked()
    width: 22; height: 22
    Rectangle {
        anchors.centerIn: parent
        width: 14; height: 14; radius: 7
        readonly property string now: root.light && root.light.on ? Colours.shown(root.light) : ""
        color: now || "transparent"
        border.width: 1.5
        border.color: now ? Qt.rgba(0, 0, 0, 0.25) : root.c.faint
        scale: hover.hovered ? 1.15 : 1
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
    Tip { c: root.c; text: "Colour"; keys: "t"; hovered: hover.hovered; x: parent.width - width; y: parent.height + 6 }
}
