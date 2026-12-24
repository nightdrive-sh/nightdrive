import QtQuick
import QtQuick.Layouts
import qs
import "Words.js" as Words

// Where the episode is: the time heard, the bar with a knob to click or drag, and what is left
RowLayout {
    id: root
    required property QtObject c
    required property var player
    readonly property real shown: drag.pressed ? drag.ratio : player.progress
    readonly property real at: drag.pressed ? drag.ratio * player.duration : player.position
    spacing: 10
    component Time: Text {
        textFormat: Text.PlainText
        Layout.minimumWidth: 36
        font.family: root.c.font; font.pixelSize: Theme.size.caption
        font.features: { "tnum": 1 }
        color: root.c.dim
    }
    Time { text: Words.clock(root.at); horizontalAlignment: Text.AlignRight }
    Item {
        id: bar
        Layout.fillWidth: true
        implicitHeight: 18
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 4; radius: 2
            color: root.c.line
            Rectangle { width: parent.width * root.shown; height: parent.height; radius: 2; color: root.c.primary }
        }
        Rectangle {
            visible: root.player.duration > 0
            x: (parent.width - width) * root.shown
            anchors.verticalCenter: parent.verticalCenter
            width: 12; height: 12; radius: 6
            color: root.c.accent
        }
        MouseArea {
            id: drag
            property real ratio: 0
            function to(x) { ratio = Math.max(0, Math.min(1, x / width)) }
            anchors.fill: parent
            enabled: root.player.duration > 0
            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            preventStealing: true
            onPressed: m => to(m.x)
            onPositionChanged: m => to(m.x)
            onReleased: root.player.seek(ratio * root.player.duration)
        }
    }
    Time { text: root.player.duration > 0 ? "−" + Words.clock(root.player.duration - root.at) : "" }
}
