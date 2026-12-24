import QtQuick
import qs
import qs.kit

// Back, play or pause, on: the bar's, and Now playing's larger ones, whose play is a filled circle
Row {
    id: root
    required property QtObject c
    required property var win
    property int size: 22
    property bool filled: false
    readonly property var player: win.player
    spacing: filled ? 28 : 14
    SkipButton { anchors.verticalCenter: parent.verticalCenter; c: root.c; size: root.size; secs: -root.win.skipBack; onClicked: root.player.skip(secs) }
    PlayButton {
        visible: root.filled
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 60; implicitHeight: 60
        c: root.c; strong: true; keys: "Space"
        on: root.player.playing; loading: root.player.loading
        onClicked: root.player.toggle()
    }
    Item {
        visible: !root.filled
        anchors.verticalCenter: parent.verticalCenter
        width: 34; height: 34
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.player.toggle() }
        Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: Icons.g(root.player.playing ? "pause" : "play"); font.family: Icons.family; font.pixelSize: root.size
            color: hover.hovered ? root.c.primary : root.c.text
            opacity: root.player.loading ? 0.45 : 1
        }
        Tip { x: (parent.width - width) / 2; y: -height - 8; c: root.c; text: root.player.playing ? "Pause" : "Play"; keys: "Space"; hovered: hover.hovered }
    }
    SkipButton { anchors.verticalCenter: parent.verticalCenter; c: root.c; size: root.size; secs: root.win.skipOn; onClicked: root.player.skip(secs) }
}
