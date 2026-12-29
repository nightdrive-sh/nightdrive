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
    // Marked, the photo draws in a little on a ground of the theme's colour
    readonly property bool marked: photo !== null && grid.marks.set[photo.file] === true
    readonly property real inset: marked ? Math.min(12, height * 0.07) : 0
    visible: spot !== null && !(grid.away !== "" && photo.file === grid.away)

    Rectangle {
        anchors.fill: parent
        visible: tile.marked
        radius: tile.big ? 5 : 0
        color: Qt.rgba(tile.grid.c.primary.r, tile.grid.c.primary.g, tile.grid.c.primary.b, 0.32)
    }
    // The place while the picture is drawn, loads and fades in
    Rectangle {
        anchors.fill: parent
        anchors.margins: tile.inset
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
        anchors.margins: tile.inset
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        source: tile.photo ? tile.grid.store.thumb(tile.photo, pixels > 200 ? "large" : "small", tile.grid.store.drawnCount) : ""
        // In a few sizes, so a step to the next often finds its pictures read already
        sourceSize.height: pixels <= 48 ? 48 : pixels <= 96 ? 96 : pixels <= 200 ? 160 : pixels <= 320 ? 320 : 512
    }
    Loader {
        id: round
        anchors.fill: parent
        anchors.margins: tile.inset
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
    // Its original is only in the cloud: a click on it fetches it
    Loader {
        anchors { right: parent.right; bottom: parent.bottom; margins: tile.inset + 5 }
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
    Loader {
        x: tile.inset + 5; y: tile.inset + 5
        active: tile.marked
        sourceComponent: Rectangle {
            width: tile.big ? 20 : 12; height: width; radius: width / 2
            color: tile.grid.c.primary
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g("check"); font.family: Icons.family; font.pixelSize: tile.big ? 13 : 8
                color: tile.grid.c.solid
            }
        }
    }
}
