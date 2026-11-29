import QtQuick
import Quickshell
import qs

// A task's number, #3183: a click copies it (PLAN.md › The task), to paste into a commit, a message or a session.
// "Copied" shows in its place for a moment.
Rectangle {
    id: chip
    required property var c
    property int number: 0
    property bool big: false
    property bool copied: false

    visible: number > 0
    implicitWidth: label.implicitWidth + (big ? 18 : 12)
    implicitHeight: big ? 26 : 20
    radius: height / 2
    // Under the pointer a lighter shade of its own tint, so it reads as the thing to click (the row's hover is darker)
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.3 : 0.12)
    Behavior on color { ColorAnimation { duration: 90 } }

    Text {
        id: label
        anchors.centerIn: parent
        text: chip.copied ? "Copied" : "#" + chip.number
        font.family: chip.copied ? chip.c.font : chip.c.mono
        font.pixelSize: chip.big ? 13 : 11.5
        color: hover.hovered ? chip.c.title : chip.c.accent
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler {
        onTapped: {
            Quickshell.execDetached(["wl-copy", "--", "#" + chip.number])
            chip.copied = true
            back.restart()
        }
    }
    Timer { id: back; interval: 1200; onTriggered: chip.copied = false }
}
