import QtQuick

// A drag that leaves the window, into any program: files as text/uri-list (Files, Mail's attachments), or a line of
// text that says what the thing is and how Claude reads it, for a terminal (Mail's threads, Tasks' tasks). The app's
// own drag is one of these with what it hands out: put one in the window, not in a row.
// The drag runs from this item, which lives as long as the window, not from the row pressed: Qt makes the drag's mime
// data a child of the item that started it and runs a nested loop until the drop, so a row recycled meanwhile took the
// data with it and the drop read freed memory (the desktop's DragOut.qml says how that crashed the shell, #3020).
// A row or its DragHandler calls picture() as it is pressed (grabToImage takes a frame to come back, too late once the
// drag runs), carry() as the drag turns active and release() as it stops. Part of the apps' kit (README.md).
Item {
    id: root
    required property QtObject c
    // The picture's: an app may set its looks, or give one of its own
    property AppDragChip chip: AppDragChip { parent: root; c: root.c; x: -2000 }     // drawn out of sight, for grabToImage
    property int actions: Qt.CopyAction
    // What the drag comes from, a drop's source: an app's own Item when its drops read something of it (Files)
    property Item source: root
    readonly property bool active: source.Drag.active
    property var grab: null                // the chip's picture: kept alive, its url is the drag's image
    property var chain: []                 // the row that started it and its parents, as they were at the start
    // A window closed meanwhile waits for it (AppDrags.after)
    onActiveChanged: if (active) AppDrags.began(root); else { chain = []; AppDrags.ended(root) }
    Component.onDestruction: AppDrags.ended(root)

    function picture(glyph, label) {
        chip.glyph = glyph
        chip.label = label
        chip.grabToImage(r => root.grab = r, Qt.size(chip.width, chip.height))
    }
    // mime: { type: text }
    function carry(item, mime) {
        if (active) return
        const up = []
        for (let o = item; o; o = o.parent) up.push(o)
        chain = up
        const drag = source.Drag
        drag.dragType = Drag.Automatic
        drag.supportedActions = actions
        drag.proposedAction = Qt.CopyAction
        drag.mimeData = mime
        drag.imageSource = grab ? grab.url : ""
        drag.hotSpot = Qt.point(chip.room - 12, chip.height / 2)     // the chip just right of the pointer
        drag.active = true
    }
    // Cancels a drag Qt hasn't started yet; one that runs goes on until the drop
    function release(item) { if (chain.indexOf(item) >= 0) source.Drag.active = false }
}
