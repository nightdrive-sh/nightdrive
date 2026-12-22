import QtQuick
import qs
import qs.kit

// One of your own notes under its message in the thread (#5670): on the theme's colour, a step stronger than the folded
// messages' tiles, with a bar at its left, so it never reads as part of the mail. A click edits it (on a link: opens the
// link); selected with the keys (ThreadPick.qml) it has a frame.
Rectangle {
    id: root
    required property QtObject c
    required property var app
    required property var note          // { id, message, text, created, updated }
    property bool picked: false
    property var openLink: null         // Thread.openLink
    signal edit()
    signal menu(point pos)

    implicitHeight: label.implicitHeight + foot.height + 28
    radius: 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.32 : 0.27)
    border.width: 2
    border.color: picked ? c.primary : "transparent"
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: if (!label.hoveredLink) root.edit() }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => root.menu(point.position) }
    Rectangle { x: 6; y: 10; width: 3; height: parent.height - 20; radius: 2; color: c.primary }
    Text { x: 20; y: 13; text: Icons.g("sticky-note"); font.family: Icons.family; font.pixelSize: 15; color: c.accent }
    Text {
        id: label
        x: 44; y: 11
        width: parent.width - x - 16
        // Escaped, with its web and email addresses as links (links.js)
        textFormat: Text.RichText
        text: root.app.rich(root.note.text)
        wrapMode: Text.Wrap; lineHeight: 1.25
        color: c.title; font.family: c.font; font.pixelSize: Theme.size.text
        onLinkActivated: link => root.openLink(link)
    }
    Text {
        id: foot
        x: 44; anchors.top: label.bottom; anchors.topMargin: 5
        text: root.app.when(new Date(root.note.created).getTime() / 1000) + (root.note.updated !== root.note.created ? "  ·  edited" : "")
        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small
    }
}
