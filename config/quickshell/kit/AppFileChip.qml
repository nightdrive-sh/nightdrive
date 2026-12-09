import QtQuick
import qs

// A file that isn't a picture, by its name (#4172): one dropped into a message field before it is sent (ClaudePaste,
// with its ×) and in your line in the thread after (AppFileRefs). A click opens it in its own app, as a task's
// attachment does (Tasks' Attachments.qml, which has its size too).
Rectangle {
    id: chip
    required property var c
    property string name: ""
    property string path: ""
    property string glyph: "file"      // a text piece's own (Ask Claude's selected text: text-cursor, #4440)
    property int room: 0               // space kept at the right for what goes over it (ClaudePaste's ×)
    property bool opens: true
    readonly property bool hovered: hover.hovered
    width: Math.min(row.implicitWidth, 300) + 24 + room
    height: 36
    radius: 8
    color: hover.hovered && opens ? c.hover : Qt.rgba(c.line.r, c.line.g, c.line.b, 0.35)
    Row {
        id: row
        x: 12; anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        Text {
            id: glyph
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(chip.glyph)
            font.family: Icons.family; font.pixelSize: 14
            color: chip.c.dim
        }
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, 300 - glyph.width - row.spacing)
            text: chip.name
            elide: Text.ElideMiddle
            font.family: chip.c.font; font.pixelSize: Theme.size.body
            color: chip.c.text
        }
    }
    HoverHandler { id: hover; cursorShape: chip.opens ? Qt.PointingHandCursor : Qt.ArrowCursor }
    // each part encoded: a # or ? in a name cut the address, a %41 in it read as A (#4775)
    TapHandler { enabled: chip.opens; onTapped: Qt.openUrlExternally("file://" + chip.path.split("/").map(encodeURIComponent).join("/")) }
}
