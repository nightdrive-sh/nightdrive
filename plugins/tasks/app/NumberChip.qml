import QtQuick
import qs
import qs.kit

// A task's number, #3183: a click copies it (PLAN.md › The task), to paste into a commit, a message or a session.
// It only asks (copy): the window copies it as c and ⌘C do (TaskEdits.copyNumber), with the same "Copied #N" toast.
// A click here never opens the row it sits on (#3916). With opens, a click opens the task instead (a session's message
// in a thread, SessionMessage.qml, #3938).
Rectangle {
    id: chip
    required property var c
    property int number: 0
    property bool big: false
    property bool opens: false
    signal copy()
    signal open()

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
        text: "#" + chip.number
        font.family: chip.c.mono
        font.pixelSize: chip.big ? 13 : 11.5
        color: hover.hovered ? chip.c.title : chip.c.accent
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    // ReleaseWithinBounds takes the press for itself: with the default policy the row's own TapHandler saw the same
    // click and opened the task as well
    TapHandler {
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: chip.opens ? chip.open() : chip.copy()
    }
    Tip {
        x: 0; y: parent.height + 8
        c: chip.c; text: (chip.opens ? "Open #" : "Copy #") + chip.number; keys: chip.opens ? "" : "C"
        hovered: hover.hovered
    }
}
