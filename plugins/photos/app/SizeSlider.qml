import QtQuick

// The photos' size in the page's header, in its few steps; the − and + beside it are the header's own buttons
Item {
    id: root
    required property QtObject c
    required property int steps
    required property int step
    signal picked(int step)
    implicitWidth: 104; implicitHeight: 36
    readonly property real run: width - knob.width
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width; height: 3; radius: 2
        color: root.c.sel
    }
    Rectangle {
        id: knob
        anchors.verticalCenter: parent.verticalCenter
        width: 13; height: 13; radius: 7
        x: root.steps > 1 ? root.run * root.step / (root.steps - 1) : 0
        color: root.c.accent
        Behavior on x { NumberAnimation { duration: 90 } }
    }
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        function at(x) { return Math.max(0, Math.min(root.steps - 1, Math.round((x - knob.width / 2) / root.run * (root.steps - 1)))) }
        onPressed: e => root.picked(at(e.x))
        onPositionChanged: e => { if (pressed && at(e.x) !== root.step) root.picked(at(e.x)) }
    }
}
