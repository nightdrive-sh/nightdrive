import QtQuick
import qs

// One photo of the timeline. There are only as many of these as there are photos in sight (PhotoGrid): scrolled out at
// one end, a tile comes in at the other as another photo. Its picture is the thumbnail, no larger than it is shown
Item {
    id: tile
    required property var grid
    required property var spot              // its place in the layout ({ p, x, y, w, h }), null for one not in use
    readonly property var photo: spot ? spot.p : null
    readonly property bool big: grid.lay.size > 60      // round corners, a fade, a word for one with no picture
    x: spot ? spot.x : 0
    y: spot ? spot.y : 0
    width: spot ? spot.w : 0
    height: spot ? spot.h : 0
    readonly property bool marked: photo !== null && grid.marks.set[photo.file] === true
    visible: spot !== null && !(grid.away !== "" && photo.file === grid.away)

    // The place while the picture is drawn, loads and fades in
    Rectangle {
        anchors.fill: parent
        visible: !image.ready || round.item !== null && round.item.opacity < 1
        radius: tile.big ? 5 : 0
        color: tile.grid.c.raised
    }
    Image {
        id: image
        readonly property bool ready: status === Image.Ready
        readonly property real pixels: tile.height * tile.grid.dpr
        visible: !tile.big
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        source: tile.photo ? tile.grid.store.thumb(tile.photo, pixels > 200 ? "large" : "small", tile.grid.store.drawnCount) : ""
        // In a few sizes, so a step to the next often finds its pictures read already
        sourceSize.height: pixels <= 48 ? 48 : pixels <= 96 ? 96 : pixels <= 200 ? 160 : pixels <= 320 ? 320 : 512
    }
    Loader {
        id: round
        anchors.fill: parent
        active: tile.big
        sourceComponent: RoundPicture {
            picture: image
            // Marked, its corners go further in than the frame's (below), whose soft edge they would show through
            radius: tile.marked ? 7 : 5
            visible: image.ready
            opacity: image.ready ? 1 : 0
            Behavior on opacity { enabled: image.ready; NumberAnimation { duration: 140 } }
            Text {
                parent: tile
                anchors.centerIn: parent
                visible: !!tile.photo && image.source == "" && !tile.grid.store.pending
                textFormat: Text.PlainText
                text: Icons.g("image"); font.family: Icons.familyLight; font.pixelSize: 22
                color: tile.grid.c.faint
            }
        }
    }
    // Its original is only in the cloud: a click on it fetches it
    Loader {
        anchors { right: parent.right; bottom: parent.bottom; margins: tile.marked ? 7 : 5 }
        active: tile.big && !!tile.photo && !tile.photo.here
        sourceComponent: Rectangle {
            width: 20; height: 16; radius: 8
            color: Qt.rgba(0.04, 0.04, 0.06, 0.55)      // over any photo
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g("cloud"); font.family: Icons.family; font.pixelSize: 11
                color: "white"
            }
        }
    }
    // In the Trash a photo is dimmer
    Rectangle { anchors.fill: parent; visible: tile.grid.trash && !tile.marked; radius: tile.big ? 5 : 0; color: tile.grid.c.bg; opacity: 0.28 }
    // Marked: a frame in the theme's bright colour on the photo's own edge, which keeps its size, and a check. A hairline
    // of the window's ground inside the frame and around the check's disc keeps them apart from a photo as violet as they
    Loader {
        anchors.fill: parent
        active: tile.marked
        sourceComponent: Item {
            id: mark
            readonly property int line: tile.big ? 3 : 2
            readonly property int disc: tile.big ? 20 : tile.height > 30 ? 12 : 8      // the smallest are 22 high
            readonly property color ground: Qt.rgba(tile.grid.c.solid.r, tile.grid.c.solid.g, tile.grid.c.solid.b, 0.45)
            Rectangle {
                anchors { fill: parent; margins: mark.line }
                radius: tile.big ? 2 : 0
                color: "transparent"
                border { width: 1; color: mark.ground }
            }
            Rectangle {
                anchors.fill: parent
                radius: tile.big ? 5 : 0
                color: "transparent"
                border { width: mark.line; color: tile.grid.c.primary }
            }
            Rectangle {
                x: mark.line + (tile.big ? 4 : 1); y: x
                width: mark.disc + 2; height: width; radius: width / 2
                color: mark.ground
                Rectangle {
                    anchors { fill: parent; margins: 1 }
                    radius: width / 2
                    color: tile.grid.c.primary
                    // In the disc's middle as it is drawn: Lucide's check is half a unit of 24 above its box's middle, and
                    // centring by whole pixels, or a glyph drawn on them, put it up to a pixel up and left
                    Text {
                        anchors { centerIn: parent; alignWhenCentered: false; verticalCenterOffset: font.pixelSize / 48 }
                        renderType: Text.QtRendering
                        textFormat: Text.PlainText
                        text: Icons.g("check"); font.family: Icons.family; font.pixelSize: mark.disc === 20 ? 14 : mark.disc === 12 ? 8 : 6
                        color: tile.grid.c.solid
                    }
                }
            }
        }
    }
}
