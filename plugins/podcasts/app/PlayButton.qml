import QtQuick
import qs
import qs.kit

// A round play or pause button: an episode's row's, and Now playing's large one (strong)
Rectangle {
    id: root
    required property QtObject c
    property bool on: false                 // it plays: a pause
    property bool loading: false            // no sound yet: the glyph is dim
    property bool strong: on
    property string tip: on ? "Pause" : "Play"
    property string keys: "p"
    signal clicked()
    implicitWidth: 34; implicitHeight: 34; radius: height / 2
    color: strong || hover.hovered ? c.primary : c.sel
    z: hover.hovered ? 1 : 0
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Text {
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: root.on ? 0 : root.width * 0.02       // a triangle's weight is at its left
        textFormat: Text.PlainText
        text: Icons.g(root.on ? "pause" : "play"); font.family: Icons.family; font.pixelSize: Math.round(root.width * 0.42)
        color: root.strong || hover.hovered ? root.c.solid : root.c.accent
        opacity: root.loading ? 0.45 : 1
    }
    Tip { x: parent.width - width; y: parent.height + 8; c: root.c; text: root.tip; keys: root.keys; hovered: hover.hovered }
}
