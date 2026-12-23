import QtQuick
import QtQuick.Effects
import qs

// What follows the pointer in a drag: a small card with a glyph and a few words, the thing's name or how many are
// dragged. AppDragOut's picture, and an app's own inside its window (Tasks, Home). lifted: no edge, a soft shadow as the
// kit's menus have (Jari, #3881), with room around the card for it, so the card is room px in from the item's corner.
// Its width comes from the words' implicitWidth, up to date as soon as they are set: a Row lays out a frame later, and
// a picture taken at once came out squeezed. Part of the apps' kit (README.md).
Item {
    id: root
    required property QtObject c
    property string glyph: ""
    property string glyphFamily: Icons.family
    property color tint: c.primary          // the glyph's
    property string label: ""
    property int elide: Text.ElideRight     // a file's name: the middle, as its end tells its kind
    property int textSize: Theme.size.small
    property int maxWidth: 320
    property color ground: c.solid
    property color edge: c.primary
    property bool lifted: false
    readonly property int room: lifted ? 24 : 0
    width: card.width + 2 * room; height: card.height + 2 * room

    RectangularShadow {
        visible: root.lifted
        anchors.fill: card
        radius: card.radius
        blur: 20
        offset.y: 6
        color: Qt.rgba(0, 0, 0, 0.6)
    }
    Rectangle {
        id: card
        x: root.room; y: root.room
        width: Math.min(root.maxWidth, 12 + 18 + 10 + name.implicitWidth + 14); height: 34
        radius: 8
        color: root.ground
        border { width: root.lifted ? 0 : 1; color: root.edge }
        Text {
            x: 12; width: 18
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g(root.glyph); font.family: root.glyphFamily; font.pixelSize: 15
            color: root.tint
        }
        Text {
            id: name
            x: 40; width: card.width - 40 - 14
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            elide: root.elide
            text: root.label; font.family: root.c.font; font.pixelSize: root.textSize
            color: root.c.title
        }
    }
}
