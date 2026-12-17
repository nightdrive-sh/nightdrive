import QtQuick

// How far something has come, as a thin bar only to look at (a Steam download's in Games, a print's in Forge): value
// 0–1 in tint, over ground. busy: under way with no telling how far, a piece of it passing from end to end. A bar that
// can be dragged (Recorder's, Deck's) is the app's own.
Rectangle {
    id: root
    required property QtObject c
    property real value: 0
    property color tint: c.primary
    property color ground: c.line       // a bar over a picture has its own (Games' cover)
    property bool busy: false
    // The value glides, not the width: a window being resized has the bar at its length at once
    property real shown: Math.max(0, Math.min(1, value || 0))
    property real phase: 0
    Behavior on shown { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
    NumberAnimation on phase {
        running: root.busy && root.visible
        loops: Animation.Infinite
        from: 0; to: 1; duration: 1400
    }
    implicitWidth: 200
    implicitHeight: 4
    radius: height / 2
    color: ground
    Rectangle {
        // The passing piece is cut at the ends by its own length, so its ends stay round without a clip
        readonly property real start: root.busy ? root.phase * 1.3 - 0.3 : 0
        x: root.width * Math.max(0, start)
        width: root.busy ? root.width * Math.min(1, start + 0.3) - x : root.width * root.shown
        height: parent.height
        radius: parent.radius
        color: root.tint
    }
}
