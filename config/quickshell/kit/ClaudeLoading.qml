import QtQuick
import qs

// A conversation being read: a quiet turning mark in the middle of ClaudeThread's empty pane (#4911). A task's thread
// not read before takes a moment (0.2 s, more behind other reads), and meanwhile the pane said "The session has said
// nothing yet.", or showed nothing at all. Grey rather than the primary colour of Working: nothing runs, it is only
// being read. It shows only once the read has taken `after` ms, so a quick one doesn't flash, and fades in.
// Also while the lines read aren't drawn yet (ClaudeFollow.drawn, #5060): the pane is never blank.
Item {
    id: root
    required property var c
    property bool loading: false
    property int after: 150
    implicitWidth: 32; implicitHeight: 32
    property bool late: false           // loading for `after` ms now
    onLoadingChanged: late = false
    visible: opacity > 0
    opacity: loading && late ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 180 } }

    Timer { interval: root.after; running: root.loading; onTriggered: root.late = true }
    Text {
        textFormat: Text.PlainText
        anchors.centerIn: parent
        text: Icons.g("loader-circle")
        font.family: Icons.familyLight
        font.pixelSize: 28
        color: root.c.dim
        RotationAnimation on rotation {
            running: root.visible && root.Window.visibility !== Window.Hidden
            from: 0; to: 360; duration: 1000; loops: Animation.Infinite
        }
    }
}
