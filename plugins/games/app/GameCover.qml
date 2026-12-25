import QtQuick
import Quickshell
import Quickshell.Widgets
import qs
import qs.kit
import "kit/FilePath.js" as FilePath

// A game's cover, on its card in the grid and on its page: 2:3, Steam's library capsule, or for a game without one (a
// .desktop game) its icon on a card of the theme's colours. While Steam downloads it, dimmed with how far at the foot.
// Round corners that cut the picture too.
ClippingRectangle {
    id: cover
    required property QtObject c
    required property var game
    readonly property bool loading: game.state === "downloading"
    radius: 10
    color: Qt.lighter(c.solid, 1.25)

    // An icon by its .desktop Icon=: a path as it is, a name through the icon theme. A path as a URL, each part encoded: one
    // with #, ? or % in it would load nothing (#4805)
    function iconSource(icon) {
        if (!icon) return ""
        if (icon.startsWith("/")) return FilePath.url(icon)
        return Quickshell.iconPath(icon, true)
    }

    Image {
        id: art
        anchors.fill: parent
        source: FilePath.url(cover.game.cover || "")
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        sourceSize: Qt.size(cover.width * 2, cover.height * 2)
    }
    // No cover: the icon, big, on the card
    Image {
        anchors.centerIn: parent
        width: cover.width * 0.5; height: width
        visible: art.status !== Image.Ready
        source: cover.iconSource(cover.game.icon)
        sourceSize: Qt.size(width * 2, height * 2)
        fillMode: Image.PreserveAspectFit
        asynchronous: true
    }
    Text {
        anchors.centerIn: parent
        visible: art.status !== Image.Ready && !cover.game.icon
        text: Icons.g("gamepad-2")
        font { family: Icons.familyLight; pixelSize: cover.width * 0.36 }
        color: cover.c.dim
    }
    Rectangle { anchors.fill: parent; radius: cover.radius; color: "#000"; opacity: cover.loading ? 0.45 : 0 }
    AppProgress {
        visible: cover.loading
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        c: cover.c
        implicitHeight: 5
        ground: Qt.rgba(1, 1, 1, 0.2)
        value: (cover.game.progress || 0) / 100
    }
}
