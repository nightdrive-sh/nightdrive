import QtQuick
import Quickshell.Widgets
import qs
import qs.kit

// Appearance › Background: the wallpapers as pictures, the one in use checked, and first a tile that adds one's own. The
// window's keys go over it (shell.qml), so it only draws.
GridView {
    id: grid
    required property QtObject c
    property var walls: []              // [{ id, name, thumb, glyph, own }], the adding tile first
    property string current: ""         // the one in use
    property int index: 0
    signal picked(int index)
    readonly property int columns: Math.max(2, Math.floor(width / 220))
    cellWidth: Math.floor(width / columns)
    cellHeight: Math.round((cellWidth - 24) * 390 / 600) + 50
    model: walls
    currentIndex: index
    highlightMoveDuration: 0
    keyNavigationEnabled: false
    clip: true
    TouchScroll { view: grid; step: grid.cellHeight }
    delegate: Item {
        id: tile
        required property var modelData
        required property int index
        width: grid.cellWidth; height: grid.cellHeight
        AppRow {
            c: grid.c
            width: parent.width - 8; height: parent.height - 8
            selected: tile.index === grid.index
            active: grid.activeFocus
            TapHandler { onTapped: grid.picked(tile.index) }
            ClippingRectangle {
                id: picture
                x: 8; y: 8
                width: parent.width - 16; height: parent.height - 42
                radius: 6
                color: grid.c.raised
                Image {
                    anchors.fill: parent
                    source: tile.modelData.thumb ? "file://" + tile.modelData.thumb : ""
                    asynchronous: true
                    fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 600
                }
                Text {
                    visible: !tile.modelData.thumb
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: Icons.g(tile.modelData.glyph || "image"); font.family: Icons.familyLight; font.pixelSize: 28
                    color: grid.c.dim
                }
                Rectangle {
                    visible: tile.modelData.id === grid.current
                    anchors { top: parent.top; right: parent.right; margins: 8 }
                    width: 22; height: 22; radius: 11
                    color: grid.c.primary
                    Text {
                        anchors.centerIn: parent
                        textFormat: Text.PlainText
                        text: Icons.g("check"); font.family: Icons.family; font.pixelSize: 13
                        color: grid.c.solid
                    }
                }
            }
            Text {
                anchors { left: picture.left; right: picture.right; leftMargin: 4; rightMargin: 4; bottom: parent.bottom; bottomMargin: 9 }
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: tile.modelData.name
                color: grid.c.text; font.family: grid.c.font; font.pixelSize: Theme.size.small
            }
        }
    }
}
