import QtQuick
import qs

// A small word to click: a preset, a kit, a grid size, a scale. on is the one in use; near (a preset turned away from)
// shows it as the starting point, dimmer.
Rectangle {
    id: chip
    required property QtObject c
    property string text
    property bool on: false
    property bool near: false
    property int pixelSize: Theme.size.small
    signal clicked()
    implicitWidth: label.implicitWidth + 18
    implicitHeight: 26
    radius: 13
    color: on ? c.sel : hover.hovered ? c.hover : "transparent"
    border.color: on ? c.primary : near ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.5) : c.line
    Text {
        id: label
        anchors.centerIn: parent
        // A chip squeezed by its layout (a program's long name in a narrow column) ends in an ellipsis inside its frame
        width: Math.min(implicitWidth, chip.width - 12)
        elide: Text.ElideRight
        text: chip.text
        font.family: chip.c.font; font.pixelSize: chip.pixelSize
        color: chip.on ? chip.c.title : chip.near ? chip.c.accent : chip.c.dim
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: chip.clicked() }
}
