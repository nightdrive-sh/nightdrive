import QtQuick
import qs
import qs.kit

// An earlier message of a long thread, folded to a thin tile: sender, a snippet of its own text and the time on one
// line, on a surface tinted with the theme's primary colour (Jari 4.12.: the raised grey read as no colour at all), so
// the thread reads as a stack above the newest message (#4413).
// A click opens it in place (Thread.qml); an unread one has a dot, as the list's rows.
Item {
    id: root
    required property QtObject c
    property string sender: ""
    property string snippet: ""
    property string time: ""
    property bool unread: false
    property bool picked: false         // the keys are on it (ThreadPick.qml)
    signal open()
    signal menu(point pos)
    // A thin tile with a little gap under it, so tiles lie as a stack rather than as a table's rows
    readonly property int tileHeight: 40
    readonly property int gap: 6
    implicitHeight: tileHeight + gap
    Rectangle {
        id: tile
        width: parent.width; height: root.tileHeight
        radius: 10
        color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.13)
        // The hover is the theme's, laid over the tile so it shows on the raised surface too
        Rectangle { anchors.fill: parent; radius: parent.radius; color: hover.hovered ? c.hover : "transparent" }
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.open() }
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => root.menu(point.position) }
        border.width: 2; border.color: root.picked ? c.primary : "transparent"
        Rectangle {
            id: dot
            visible: root.unread
            x: 7; anchors.verticalCenter: parent.verticalCenter
            width: 6; height: 6; radius: 3
            color: c.primary
        }
        Text {
            id: name
            textFormat: Text.PlainText
            x: 16; anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, parent.width * 0.3); elide: Text.ElideRight
            text: root.sender; color: c.accent
            font.family: c.font; font.pixelSize: Theme.size.text
            font.weight: root.unread ? Theme.weight.demibold : Theme.weight.medium
        }
        Text {
            textFormat: Text.PlainText
            anchors.left: name.right; anchors.leftMargin: 14; anchors.right: date.left; anchors.rightMargin: 14
            anchors.baseline: name.baseline
            elide: Text.ElideRight
            text: root.snippet
            color: hover.hovered ? c.text : c.dim; font.family: c.font; font.pixelSize: Theme.size.body
        }
        Text {
            id: date
            anchors.right: parent.right; anchors.rightMargin: 16; anchors.baseline: name.baseline
            text: root.time; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
        }
    }
}
