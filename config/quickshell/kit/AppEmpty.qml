import QtQuick
import qs

// What a page or pane says while it has nothing to show: a short first line ("No session yet.") and under it what to
// do next, in quiet text, centred. It wraps at a reading width (`most`, ~50 characters) however wide the pane is: a
// hint stretched across a wide pane read as one long line (Jari #3924). Place it with anchors.centerIn; `room` is the
// width it may take where it sits, the parent's less a margin unless the caller centres it in something narrower.
Column {
    id: root
    required property QtObject c
    property string title: ""
    property string text: ""
    property real most: 400
    property real room: parent ? parent.width - 40 : most
    property int size: Theme.size.text
    // A danger-coloured body: the backend's error in the empty place (Recorder)
    property bool danger: false
    width: Math.max(0, Math.min(most, room))
    spacing: 6

    Text {
        visible: text !== ""
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: root.title
        font.family: root.c.font; font.pixelSize: root.size
        color: root.c.dim
    }
    Text {
        visible: text !== ""
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        lineHeight: 1.3
        textFormat: Text.PlainText
        text: root.text
        font.family: root.c.font; font.pixelSize: root.size
        color: root.danger ? root.c.danger : root.c.faint
    }
}
