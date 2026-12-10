import QtQuick
import qs

// A colour picked from swatches in rows that fit its width (Calendar's calendar colour, Tasks' project look, #4966):
// each a round swatch, the one in use with a check over it, the keys' place a ring in the theme colour around it. A
// narrow window gets more rows, not a cut row. It holds no keys: the panel moves cursor (perRow for ↑ ↓) and picks.
// swatches: [{ color, name, own }]: color "" is none (a ring in the dim colour, Tasks' plain folder), own marks the
// colour a thing comes with apart from the palette's, by a ring of the card inside it (Calendar's server colour).
// Part of the apps' kit (README.md).
Flow {
    id: root
    required property QtObject c
    property var swatches: []
    property int current: -1            // the swatch in use: a check over it
    property int cursor: -1             // the keys' place: a ring around it
    property bool showCursor: true      // false while the keys are elsewhere in the panel
    property int size: 34
    readonly property int perRow: Math.max(1, Math.floor((width + spacing) / (size + spacing)))
    signal clicked(int i)
    signal hoveredAt(int i)             // the pointer came onto it: a panel may move its cursor there
    spacing: 10

    Repeater {
        model: root.swatches
        delegate: Item {
            id: sw
            required property var modelData
            required property int index
            readonly property bool none: !modelData.color
            width: root.size; height: root.size
            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: "transparent"
                border.width: 2
                border.color: root.showCursor && sw.index === root.cursor ? root.c.primary
                            : hover.hovered ? root.c.line : "transparent"
            }
            Rectangle {
                anchors.centerIn: parent
                width: root.size - 10; height: width; radius: width / 2
                color: sw.none ? "transparent" : sw.modelData.color
                border.width: sw.none ? 1.5 : sw.modelData.own ? 3 : 0
                border.color: sw.none ? root.c.dim : root.c.solid
            }
            // Dark over the colours, which are light; the dim colour over none
            Text {
                visible: sw.index === root.current
                anchors.centerIn: parent
                text: Icons.g("check"); textFormat: Text.PlainText; font.family: Icons.family; font.pixelSize: 14
                color: sw.none ? root.c.dim : root.c.solid
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; onHoveredChanged: if (hovered) root.hoveredAt(sw.index) }
            TapHandler { onTapped: root.clicked(sw.index) }
        }
    }
}
