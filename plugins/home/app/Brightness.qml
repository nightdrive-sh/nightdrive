import QtQuick
import qs

// A light's brightness as a slider: the track, its lit part in the lamp's yellow (Theme.caution, as the top bar's Home
// menu has a light that's on), a knob. A drag or a click sets it, sent every sendEvery ms while dragging and once more where
// it is let go; the wheel steps it by 5 %. Off, the lit part is gone and a drag turns the light on.
Item {
    id: root
    required property QtObject c
    property real value: 0              // 0..1, the light's as Home Assistant has it
    signal chosen(real pct)             // 0–100: a value chosen
    readonly property real shown: drag.pressed ? local : value
    property real local: 0
    readonly property int sendEvery: 150     // ms between sends during a drag
    implicitHeight: 24
    opacity: enabled ? 1 : 0.4

    function at(x) { return Math.max(0, Math.min(1, (x - knob.width / 2) / Math.max(1, width - knob.width))) }

    Rectangle {
        id: track
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: 6
        radius: 3
        color: root.c.line
        Rectangle {
            width: knob.x + knob.width / 2
            height: parent.height
            radius: parent.radius
            color: Theme.caution
            visible: root.shown > 0
        }
    }
    Rectangle {
        id: knob
        width: 16; height: 16; radius: 8
        anchors.verticalCenter: parent.verticalCenter
        x: root.shown * (root.width - width)
        color: root.shown > 0 ? Theme.title : root.c.dim
        border.width: 1
        border.color: Qt.rgba(0, 0, 0, 0.25)
        scale: drag.pressed ? 1.15 : (drag.containsMouse ? 1.08 : 1)
        Behavior on scale { NumberAnimation { duration: 90 } }
        Behavior on x { enabled: !drag.pressed; NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }

    MouseArea {
        id: drag
        anchors.fill: parent
        anchors.topMargin: -6; anchors.bottomMargin: -6     // a larger target than the thin track
        enabled: root.enabled
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        onPressed: e => { root.local = root.at(e.x); sender.restart() }
        onPositionChanged: e => { if (pressed) { root.local = root.at(e.x); if (!sender.running) sender.restart() } }
        onReleased: { sender.stop(); root.chosen(Math.round(root.local * 100)) }
        onWheel: w => {
            const step = (w.angleDelta.y || w.angleDelta.x) > 0 ? 5 : -5
            root.chosen(Math.max(0, Math.min(100, Math.round(root.value * 100) + step)))
        }
    }
    Timer { id: sender; interval: root.sendEvery; onTriggered: if (drag.pressed) root.chosen(Math.round(root.local * 100)) }
}
