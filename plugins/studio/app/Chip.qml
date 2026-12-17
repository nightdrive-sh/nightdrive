import QtQuick
import qs

// A small word to click: a preset, a kit, a grid size, a scale. on is the one in use; near (a preset turned away from)
// shows it as the starting point, dimmer. large is the transport bar's size, the height of the kit's large buttons
// beside it (#5308). tinted: it stands on the selection colour (the Mixer's picked column, #5340), where the plain
// chip's sel fill and its line vanished: off, it is cut out in the window's own colour; on, the theme's colour fills it.
Rectangle {
    id: chip
    required property QtObject c
    property string text
    property bool on: false
    property bool near: false
    property bool large: false
    property bool tinted: false
    property int pixelSize: Theme.size.body
    signal clicked()
    implicitWidth: label.implicitWidth + (large ? 26 : 18)
    implicitHeight: large ? 36 : 26
    radius: height / 2
    color: tinted ? (on ? c.textSel : hover.hovered ? c.raised : c.solid)
                  : on ? c.sel : hover.hovered ? c.hover : "transparent"
    border.color: on ? c.primary : near ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.5)
                       : tinted ? Qt.lighter(c.line, 1.25) : c.line
    Text {
        id: label
        anchors.centerIn: parent
        // A chip squeezed by its layout (a program's long name in a narrow column) ends in an ellipsis inside its frame
        width: Math.min(implicitWidth, chip.width - 12)
        elide: Text.ElideRight
        text: chip.text
        font.family: chip.c.font; font.pixelSize: chip.pixelSize
        color: chip.on ? chip.c.title : chip.near ? chip.c.accent : chip.tinted ? chip.c.text : chip.c.dim
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: chip.clicked() }
}
