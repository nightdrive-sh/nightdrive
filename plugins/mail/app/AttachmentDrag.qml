import QtQuick
import qs
import qs.kit

// An attachment dragged out of a message's header (Attachments.qml) goes as a file, text/uri-list: onto a folder in
// Files, the desktop, a chat, a browser's upload, or a message being written (#4059). A drop target takes a file, not
// a part of a mail, so the attachment is written out first: as its chip is pressed, parts.py open copies it to the
// cache by the message (as a click to open it does), and the drag hands out that file. It is a copy (CopyAction only):
// the drop target copies it where it goes, and the cache keeps its own until it is cleared.
// The write takes a moment; a drag that turns active before it is done waits for it and starts as it comes, if the
// button is still held. Each press writes it again, so a file moved or removed from the cache meanwhile is there again.
// The drag runs from this item, which lives as long as its window, not from the chip pressed: Qt makes the drag's
// mime data a child of the item that started it and runs a nested loop until the drop, so a chip recycled meanwhile
// (the thread refreshed under the drag) took the data with it and the drop read freed memory (the desktop's
// DragOut.qml says how that crashed the shell, #3020; OutDrag.qml and Files' FileDrag.qml do the same).
// What follows the pointer is a chip with the file's name. grabToImage takes a frame to come back, too late once the
// drag runs, so prepare() makes it as the chip is pressed.
Item {
    id: root
    required property QtObject c
    required property var nm               // Notmuch.qml: writes the part out
    property var grab: null                // the chip's picture: kept alive, its url is the drag's image
    property var chain: []
    property int press: 0                  // counts presses, so a write that comes back late for an old one is dropped
    property string path: ""               // the pressed attachment's file, once written
    property var waiting: null             // the chip whose drag waits for the file
    readonly property bool active: src.Drag.active

    function url(p) { return "file://" + p.split("/").map(encodeURIComponent).join("/") }

    // As a chip is pressed: its picture, and its file written out for the drag that may follow
    function prepare(msg, f) {
        chip.label = f.name || "attachment"
        chip.grabToImage(r => root.grab = r, Qt.size(chip.width, chip.height))
        const n = ++press
        path = ""
        waiting = null
        nm.part("open", msg.id, f.part, f.name, r => {
            if (n !== root.press || r.error || !r.path) return
            root.path = r.path
            if (root.waiting) { const item = root.waiting; root.waiting = null; go(item) }
        })
    }
    // The chip's DragHandler turned active: the drag starts now, or as soon as the file is written
    function start(item) {
        if (src.Drag.active) return
        if (path) go(item)
        else waiting = item
    }
    function go(item) {
        if (src.Drag.active || !path) return
        const c = []
        for (let o = item; o; o = o.parent) c.push(o)
        chain = c
        src.Drag.mimeData = { "text/uri-list": url(path) + "\r\n" }
        src.Drag.imageSource = grab ? grab.url : ""
        src.Drag.hotSpot = Qt.point(-12, chip.height / 2)     // the chip just right of the pointer
        src.Drag.active = true
    }
    // The button let go before the drag began (a click, or the file still being written): nothing goes
    function release(item) {
        if (waiting === item) waiting = null
        if (chain.indexOf(item) >= 0) src.Drag.active = false
    }

    // Drawn out of sight, for grabToImage. Its width comes from the name's implicitWidth, up to date as soon as the
    // name is set (a Row lays out a frame later, and the picture came out squeezed: FileDrag.qml)
    Rectangle {
        id: chip
        property string label: ""
        x: -2000; y: 0
        width: Math.min(320, 12 + 18 + 10 + name.implicitWidth + 14); height: 34
        radius: 8
        color: root.c.solid
        border.color: root.c.primary
        Text {
            x: 12; width: 18
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("file"); font.family: Icons.family; font.pixelSize: 15
            color: root.c.primary
        }
        Text {
            id: name
            x: 40; width: chip.width - 40 - 14
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            elide: Text.ElideMiddle
            text: chip.label; font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.title
        }
    }

    Item {
        id: src
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.onActiveChanged: if (!Drag.active) root.chain = []
    }
}
