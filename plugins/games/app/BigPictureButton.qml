import QtQuick
import qs
import qs.kit

// Steam's Big Picture, beside the window's name (#5946): its icon and name, the icon alone where the tabs leave less room.
// Sizes follow the window (k), as the view tabs' do.
Item {
    id: root
    required property QtObject c
    property real k: 1
    property bool tv: false
    property real room: Infinity          // px it may take
    signal clicked()

    readonly property color tone: hover.hovered ? c.title : c.dim
    readonly property bool named: glyph.implicitWidth + row.spacing + label.implicitWidth <= room
    implicitWidth: row.implicitWidth
    implicitHeight: Math.round(28 * k)

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        spacing: Math.round(8 * root.k)
        Text {
            id: glyph
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g("tv")
            color: root.tone
            font { family: Icons.familyLight; pixelSize: Math.round(16 * root.k) }
        }
        Text {
            id: label
            visible: root.named
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: "Big Picture"
            color: root.tone
            font { family: root.c.font; pixelSize: Theme.px(13 * root.k) }
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Tip {
        y: parent.height + 8
        c: root.c; hovered: hover.hovered; keys: root.tv ? "" : "b"
        maxWidth: 330; wrap: true
        text: "Steam full screen, made for a controller. Hold the Xbox button to open it, and to come back."
    }
}
