import QtQuick
import qs
import qs.kit

// Back or on by so many seconds: a turning arrow with the number in it
Item {
    id: root
    required property QtObject c
    required property int secs              // below 0: back
    property int size: 22
    signal clicked()
    implicitWidth: size + 10; implicitHeight: size + 10
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Text {
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: Icons.g(root.secs < 0 ? "rotate-ccw" : "rotate-cw"); font.family: Icons.familyLight; font.pixelSize: root.size
        color: hover.hovered ? root.c.primary : root.c.text
    }
    Text {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 0.5
        textFormat: Text.PlainText
        text: Math.abs(root.secs)
        font.family: root.c.font; font.pixelSize: Math.round(root.size * (Math.abs(root.secs) > 99 ? 0.26 : 0.34)); font.weight: Theme.weight.bold
        color: hover.hovered ? root.c.primary : root.c.text
    }
    Tip { x: (parent.width - width) / 2; y: -height - 8; c: root.c; text: (root.secs < 0 ? "Skip back " : "Skip forward ") + Math.abs(root.secs) + " s"; keys: root.secs < 0 ? "←" : "→"; hovered: hover.hovered }
}
