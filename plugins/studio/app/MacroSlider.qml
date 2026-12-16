import QtQuick
import qs

// One of the synth's controls (and the mix's): its name, and what it does at either end in plain words ("Dark …
// Bright"), so a turn can be predicted before it is heard. Drag anywhere along it, or scroll; a double click puts it
// back where it started. started and finished frame a drag (one undo step), moved comes on every change.
Item {
    id: sl
    required property QtObject c
    property string label
    property string from: ""
    property string to: ""
    property real value: 0
    property real reset: 0.5
    property color fill: c.primary
    property bool showValue: true          // 0–100 under the pointer: off where the label says the value
    property bool large: false             // the song panel's size (#5316): its label as the panel's labels, a thicker groove
    signal moved(real v)
    signal started()
    signal finished()
    implicitHeight: large ? 56 : 46
    implicitWidth: 160

    Text {
        id: name
        text: sl.label
        font.family: sl.c.font; font.pixelSize: sl.large ? Theme.size.text : Theme.size.body
        font.weight: sl.large ? Theme.weight.medium : Theme.weight.normal
        color: area.containsMouse || area.pressed ? sl.c.title : sl.c.text
    }
    Text {
        anchors.right: parent.right; anchors.baseline: name.baseline
        text: Math.round(sl.value * 100)
        font.family: sl.c.font; font.pixelSize: Theme.size.caption
        color: sl.c.faint
        visible: sl.showValue && (area.containsMouse || area.pressed)
    }
    Rectangle {
        id: groove
        y: name.height + (sl.large ? 6 : 4); width: parent.width; height: sl.large ? 8 : 6; radius: height / 2
        color: Qt.rgba(1, 1, 1, 0.08)
        Rectangle {
            width: Math.max(height, parent.width * sl.value); height: parent.height; radius: height / 2
            color: sl.fill
            opacity: area.pressed ? 1 : 0.8
        }
        Rectangle {
            x: parent.width * sl.value - width / 2; anchors.verticalCenter: parent.verticalCenter
            width: sl.large ? 14 : 12; height: width; radius: width / 2
            color: sl.c.title
            visible: area.containsMouse || area.pressed
        }
    }
    Text {
        anchors.left: parent.left; anchors.top: groove.bottom; anchors.topMargin: 3
        text: sl.from
        font.family: sl.c.font; font.pixelSize: sl.large ? Theme.size.small : Theme.size.caption
        color: sl.c.faint
    }
    Text {
        anchors.right: parent.right; anchors.top: groove.bottom; anchors.topMargin: 3
        text: sl.to
        font.family: sl.c.font; font.pixelSize: sl.large ? Theme.size.small : Theme.size.caption
        color: sl.c.faint
    }

    MouseArea {
        id: area
        anchors.fill: parent
        anchors.topMargin: name.height - 6; anchors.bottomMargin: -2
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        function at(x) { return Math.max(0, Math.min(1, x / groove.width)) }
        onPressed: m => { sl.started(); sl.moved(at(m.x)) }
        onPositionChanged: m => { if (pressed) sl.moved(at(m.x)) }
        onReleased: sl.finished()
        onDoubleClicked: { sl.started(); sl.moved(sl.reset); sl.finished() }
        onWheel: w => {
            sl.started()
            sl.moved(Math.max(0, Math.min(1, sl.value + (w.angleDelta.y > 0 ? 0.03 : -0.03))))
            sl.finished()
        }
    }
}
