import QtQuick
import qs

// A button of Tasks: a glyph and a word in a soft pill. strong: filled with the theme colour (Do task), the one
// the page leads to; quiet: no ground until the pointer is on it (Back, Done); tinted: a ground of the theme colour,
// soft, for choices on a coloured card (Claude's question's options, #3885).
Rectangle {
    id: b
    required property var c
    property string text: ""
    property string glyph: ""
    property bool strong: false
    property bool quiet: false
    property bool tinted: false
    property color hoverColor: c.hover      // under the pointer; a coloured card gives its own, which shows on it
    property bool busy: false
    property int glyphSize: 15
    signal clicked()

    implicitWidth: row.implicitWidth + (text ? 30 : 20)
    implicitHeight: 36
    radius: height / 2
    color: strong ? (hover.hovered ? Qt.lighter(c.primary, 1.12) : c.primary)
         : tinted ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.34 : 0.2)
         // Quiet at rest is the hover colour with no alpha, not "transparent" (black): the fade to hover went through a
         // dark grey, a flash under the pointer (Jari, #3885)
         : hover.hovered ? hoverColor : quiet ? Qt.rgba(hoverColor.r, hoverColor.g, hoverColor.b, 0) : c.raised
    border.width: strong || quiet || tinted ? 0 : 1
    border.color: c.divider
    opacity: enabled ? 1 : 0.45
    Behavior on color { ColorAnimation { duration: 120 } }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8
        Text {
            id: glyphText
            visible: b.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(b.glyph)
            font.family: Icons.familyLight
            font.pixelSize: b.glyphSize
            color: b.strong ? b.c.solid : b.c.text
            // Turns while busy, and stands straight again after: a stopped animation leaves its angle where it was
            RotationAnimation on rotation {
                running: b.busy; from: 0; to: 360; duration: 1100; loops: Animation.Infinite
                onRunningChanged: if (!running) glyphText.rotation = 0
            }
        }
        Text {
            visible: b.text !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: b.text
            font.family: b.c.font
            font.pixelSize: 14
            font.weight: b.strong ? Font.DemiBold : Font.Medium
            color: b.strong ? b.c.solid : b.c.text
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: if (b.enabled) b.clicked() }
}
