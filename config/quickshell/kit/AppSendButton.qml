import QtQuick
import qs

// The send arrow at the end of a message field (Claude's conversations, Chat's composer, #5186): lit in the primary
// colour once there is something to send (ready), and under the pointer a fill as the kit's other glyph buttons, a
// deeper one while pressed, and the pointing hand. With nothing to send it is only the faint arrow: no fill, the plain
// pointer, and a tap does nothing. The field beside it keeps its text cursor, as the button covers only itself.
Rectangle {
    id: root
    required property QtObject c
    property bool ready: false
    // Bound to the pointer; a preview (a picture of the hovered look) may set them itself
    property bool hovered: hover.hovered
    property bool pressed: tap.pressed
    signal clicked()
    implicitWidth: 28; implicitHeight: 28; radius: 8
    readonly property bool lit: ready && hovered
    // From the hover colour with no alpha, not "transparent" (black), so the fade doesn't pass through grey (AppButton)
    // Pressed counts without the pointer over it too: a touch has no hover
    color: ready && pressed ? c.sel : lit ? c.hover : Qt.rgba(c.hover.r, c.hover.g, c.hover.b, 0)
    Behavior on color { ColorAnimation { duration: 90 } }
    HoverHandler { id: hover; cursorShape: root.ready ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler { id: tap; onTapped: if (root.ready) root.clicked() }
    Text {
        textFormat: Text.PlainText
        anchors.centerIn: parent
        text: Icons.g("arrow-up")
        font.family: Icons.familyMedium; font.pixelSize: 16
        color: !root.ready ? root.c.faint : root.lit ? Qt.lighter(root.c.primary, 1.15) : root.c.primary
    }
}
