import QtQuick
import qs

// What plays, on which device: the podcast's name, or the other device's while it plays there
Row {
    id: root
    required property QtObject c
    required property var player
    property bool link: false               // the podcast's name leads to its page
    signal clicked()
    readonly property string device: player.elsewhere
    spacing: 6
    Text {
        visible: root.device !== ""
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: Icons.g("headphones"); font.family: Icons.family; font.pixelSize: 12
        color: root.c.ok
    }
    Text {
        width: root.width - (root.device ? 18 : 0)
        elide: Text.ElideRight; textFormat: Text.PlainText
        text: root.device ? "On " + root.device : root.player.episode ? root.player.episode.podcast : ""
        font.family: root.c.font; font.pixelSize: Theme.size.body
        font.underline: hover.hovered
        color: root.device ? root.c.ok : root.link ? root.c.accent : root.c.dim
        HoverHandler { id: hover; enabled: root.link; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: root.link; onTapped: root.clicked() }
    }
}
