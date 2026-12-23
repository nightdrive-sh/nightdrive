import QtQuick

// One photo on the viewer's stage: its thumbnail at once, and the photo itself over it once read. The stage puts it in its
// place, turned out of sight or zoomed, and says how sharp it needs to be (pixels, across)
Item {
    id: root
    required property var store
    property var photo: null
    property bool sharp: false              // read the photo itself: not while the keys run through many
    property real pixels: 0
    readonly property size read: Qt.size(picture.implicitWidth, picture.implicitHeight)     // as sharp as it is now
    readonly property bool whole: picture.status === Image.Ready
    // Upright, whatever the index knew: a photo not read yet has no size there
    readonly property size natural: photo && photo.width && photo.height ? Qt.size(photo.width, photo.height)
                                    : picture.status === Image.Ready ? Qt.size(picture.implicitWidth, picture.implicitHeight)
                                    : small.status === Image.Ready ? Qt.size(small.implicitWidth, small.implicitHeight) : Qt.size(4, 3)
    readonly property bool failed: !!photo && sharp && store.unreadable(photo, store.pictureCount)
    visible: photo !== null

    // What to ask Qt for: it fits the photo in the box before turning it upright, so the box has the longer side both ways
    function box(across, size) {
        const side = Math.ceil(across * Math.max(1, size.height / size.width))
        return across > 0 ? Qt.size(side, side) : undefined
    }
    // What Qt can't read, by its name or once tried, `photos view` makes a copy of
    function ask() { if (sharp && photo && !store.whole(photo, 0)) store.wantWhole(photo, false) }
    onSharpChanged: ask()
    onPhotoChanged: ask()

    Rectangle { anchors.fill: parent; visible: !small.ready && !root.whole; color: Qt.rgba(1, 1, 1, 0.05) }
    Image {
        id: small
        readonly property bool ready: status === Image.Ready
        anchors.fill: parent
        visible: !root.whole
        asynchronous: true
        source: root.photo ? root.store.thumb(root.photo, "large", root.store.drawnCount) : ""
    }
    Image {
        id: picture
        anchors.fill: parent
        autoTransform: true                 // a phone's photo stored on its side shows upright
        asynchronous: true
        retainWhileLoading: true            // the last sharpness stays until the next is read
        smooth: true
        mipmap: false
        // Only as large as it is shown: a 50-megapixel photo whole takes 200 MB
        sourceSize: root.box(root.pixels, root.natural)
        source: root.sharp && root.photo ? root.store.whole(root.photo, root.store.pictureCount) : ""
        onStatusChanged: {
            if (!root.photo) return
            if (status === Image.Ready) root.store.showed(root.photo)
            else if (status === Image.Error) root.store.wantWhole(root.photo, true)
        }
    }
}
