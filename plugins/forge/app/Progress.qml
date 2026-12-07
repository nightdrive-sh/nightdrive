import QtQuick

// How far something is, only to look at. Its face is the kit's AppProgress's (#4467: value 0–1, tint, busy: under way
// with no telling how far), which takes its place once it has landed in dev.
Rectangle {
    id: root
    required property QtObject c
    property real value: 0
    property color tint: c.primary
    property bool busy: false
    implicitWidth: 200
    implicitHeight: 4
    radius: height / 2
    color: c.line
    clip: true
    Rectangle {
        id: bar
        height: parent.height; radius: parent.radius
        width: root.busy ? parent.width * 0.3 : parent.width * Math.max(0, Math.min(1, root.value))
        color: root.tint
        Behavior on width { enabled: !root.busy; NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
        NumberAnimation on x {
            running: root.busy && root.visible; loops: Animation.Infinite
            from: -root.width * 0.3; to: root.width; duration: 1400
            onRunningChanged: if (!running) bar.x = 0
        }
    }
}
