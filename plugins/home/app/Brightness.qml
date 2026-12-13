import QtQuick
import qs

// A light's brightness as a slider: the track, its lit part in the lamp's yellow (Theme.caution, as the top bar's Home
// menu has a light that's on), a knob. A number's slider is the same one in the theme's colour (SliderBlock). A drag or a
// click sets it, sent every sendEvery ms while dragging and once more where
// it is let go; the wheel steps it by 5 %. Off, the lit part is gone and a drag turns the light on.
Item {
    id: root
    required property QtObject c
    property real value: 0              // 0..1, the light's as Home Assistant has it
    property color tint: Theme.caution   // the lit part; a number's slider (SliderBlock) has the theme's colour
    property color track: c.line         // the rest of it; a highlighted block's is the theme's (BlockFrame.track)
    property bool whole: true           // chosen gives whole per cents; false: as fine as the pointer
    property bool live: true            // sent while dragging; false: only where it is let go
    property real wheelStep: 5          // % a notch; 0: the wheel scrolls the page over it
    signal chosen(real pct)             // 0–100: a value chosen
    signal dragged(real pct)            // where a drag is now, sent or not; -1 once it is let go
    function given(v) { return whole ? Math.round(v * 100) : v * 100 }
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
        color: root.track
        Rectangle {
            width: knob.x + knob.width / 2
            height: parent.height
            radius: parent.radius
            color: root.tint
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
        onPressed: e => { root.local = root.at(e.x); root.dragged(root.given(root.local)); if (root.live) sender.restart() }
        onPositionChanged: e => {
            if (!pressed) return
            root.local = root.at(e.x)
            root.dragged(root.given(root.local))
            if (root.live && !sender.running) sender.restart()
        }
        onReleased: { sender.stop(); root.chosen(root.given(root.local)); root.dragged(-1) }
        onCanceled: { sender.stop(); root.dragged(-1) }
        onWheel: w => {
            if (!root.wheelStep) { w.accepted = false; return }
            const step = (w.angleDelta.y || w.angleDelta.x) > 0 ? root.wheelStep : -root.wheelStep
            root.chosen(Math.max(0, Math.min(100, root.given(root.value) + step)))
        }
    }
    Timer { id: sender; interval: root.sendEvery; onTriggered: if (drag.pressed) root.chosen(root.given(root.local)) }
}
