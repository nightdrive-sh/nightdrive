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
    visible: spot !== null && !(grid.away !== "" && photo.file === grid.away)

    // The place while the picture loads
    Rectangle {
        anchors.fill: parent
        visible: !image.ready || image.opacity < 1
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
        anchors.fill: parent
        active: tile.big
        sourceComponent: RoundPicture {
            picture: image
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
}
