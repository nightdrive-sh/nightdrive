import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Format.js" as Format

// The previews' play controls, a sound's (AudioPlayer) and a video's (VideoPlayer) alike: Play / Pause, the time played,
// a bar of the place in it (a click or a drag seeks) and the length. It only shows and asks: the player it is given
// (playing, position, duration in seconds) does the playing, on toggled() and seeked(seconds).
Item {
    id: root
    required property QtObject c
    property bool playing: false
    property real position: 0                 // seconds
    property real duration: 0                 // seconds
    property bool ready: true                 // something to play: the bar seeks only then
    property bool big: false                  // the big preview's larger size, with p on the button's tip
    signal toggled()
    signal seeked(real seconds)
    readonly property real progress: duration > 0 ? Math.min(1, position / duration) : 0
    implicitHeight: big ? 64 : 44
    implicitWidth: 320

    RowLayout {
        anchors.fill: parent
        spacing: root.big ? 14 : 8

        AppIconButton {
            Layout.preferredWidth: root.big ? 44 : 30
            Layout.preferredHeight: root.big ? 44 : 30
            c: root.c
            glyph: root.playing ? "pause" : "play"
            glyphSize: root.big ? 22 : 15
            glyphColor: root.playing ? root.c.accent : root.c.dim
            tip: root.playing ? "Pause" : "Play"
            keys: root.big ? "p" : ""
            onClicked: root.toggled()
        }
        Text {
            text: Format.length(bar.dragging ? bar.dragAt * root.duration : root.position)
            color: root.c.dim; font.family: root.c.font; font.pixelSize: root.big ? Theme.size.body : Theme.size.caption
            font.features: { "tnum": 1 }
        }
        // The place in it: a click goes there, a drag shows where and goes there on release
        Item {
            id: bar
            Layout.fillWidth: true
            Layout.preferredHeight: 24
            property bool dragging: false
            property real dragAt: 0
            readonly property real shown: dragging ? dragAt : root.progress
            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                height: root.big ? 4 : 3; radius: height / 2
                color: root.c.divider
                Rectangle { width: parent.width * bar.shown; height: parent.height; radius: parent.radius; color: root.c.accent }
            }
            Rectangle {
                visible: root.duration > 0 && (root.playing || root.position > 0 || bar.dragging || seekArea.containsMouse)
                width: root.big ? 12 : 10; height: width; radius: width / 2
                x: bar.shown * (bar.width - width)
                anchors.verticalCenter: parent.verticalCenter
                color: root.c.accent
            }
            MouseArea {
                id: seekArea
                anchors.fill: parent
                hoverEnabled: true
                enabled: root.duration > 0 && root.ready
                cursorShape: Qt.PointingHandCursor
                function at(x) { return Math.max(0, Math.min(1, x / width)) }
                onPressed: m => { bar.dragging = true; bar.dragAt = at(m.x) }
                onPositionChanged: m => { if (bar.dragging) bar.dragAt = at(m.x) }
                onReleased: m => {
                    bar.dragging = false
                    root.seeked(at(m.x) * root.duration)   // paused, it moves the place and stays paused
                }
                onCanceled: bar.dragging = false
            }
        }
        Text {
            text: root.duration > 0 ? Format.length(root.duration) : "–:––"
            color: root.c.faint; font.family: root.c.font; font.pixelSize: root.big ? Theme.size.body : Theme.size.caption
            font.features: { "tnum": 1 }
        }
    }
}
