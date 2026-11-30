import QtQuick
import qs

// A task's mark where a checkbox used to be: what its Claude session is doing (Status.js). Working turns; asking and
// permission are red and orange; replied and done are a dot in the theme colour, as an unread message; failed a red
// alert; a closed or stopped session a hollow ring; no session, a faint ring. A done task: a check.
Item {
    id: m
    required property var c
    property string kind: ""
    property bool done: false
    implicitWidth: 22
    implicitHeight: 22

    readonly property bool glyph: done || ["working", "asking", "permission", "failed"].indexOf(kind) >= 0
    readonly property color tint: kind === "asking" || kind === "failed" ? c.danger : kind === "permission" ? c.warning
                                : kind === "working" || kind === "replied" || kind === "done" ? c.primary : c.faint

    Rectangle {
        anchors.centerIn: parent
        visible: !m.glyph
        width: m.kind === "replied" || m.kind === "done" ? 10 : 14
        height: width
        radius: width / 2
        color: m.kind === "replied" || m.kind === "done" ? m.tint : "transparent"
        border.width: m.kind === "replied" || m.kind === "done" ? 0 : 1.5
        border.color: m.kind === "closed" || m.kind === "stopped" ? m.c.dim : m.c.faint
    }
    Text {
        id: icon
        anchors.centerIn: parent
        visible: m.glyph
        text: Icons.g(m.done ? "check" : m.kind === "working" ? "loader-circle" : m.kind === "failed" ? "circle-alert"
                      : m.kind === "permission" ? "shield-alert" : "message-circle-question")
        font.family: Icons.familyLight
        font.pixelSize: 17
        color: m.done ? m.c.dim : m.tint
        RotationAnimation on rotation {
            running: m.kind === "working" && !m.done
            from: 0; to: 360; duration: 1400; loops: Animation.Infinite
            // A stopped animation leaves rotation where it was, so the next glyph (asking's question mark) would
            // stand tilted until a restart (#3931): set it upright again.
            onRunningChanged: if (!running) icon.rotation = 0
        }
    }
}
