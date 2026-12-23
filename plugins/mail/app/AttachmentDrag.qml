import QtQuick
import qs.kit
import "kit/FilePath.js" as FilePath

// An attachment dragged out of a message's header (Attachments.qml) goes as a file (the kit's AppDragOut,
// text/uri-list): onto a folder in Files, the desktop, a chat, a browser's upload, or a message being written (#4059).
// A drop target takes a file, not a part of a mail, so the attachment is written out first: as its chip is pressed,
// parts.py open copies it to the cache by the message (as a click to open it does), and the drag hands out that file.
// It is a copy: the drop target copies it where it goes, and the cache keeps its own until it is cleared.
// The write takes a moment; a drag that turns active before it is done waits for it and starts as it comes, if the
// button is still held. Each press writes it again, so a file moved or removed from the cache meanwhile is there again.
AppDragOut {
    id: root
    required property var nm               // Notmuch.qml: writes the part out
    property int press: 0                  // counts presses, so a write that comes back late for an old one is dropped
    property string path: ""               // the pressed attachment's file, once written
    property var waiting: null             // the chip whose drag waits for the file
    chip.elide: Text.ElideMiddle

    // As a chip is pressed: its picture, and its file written out for the drag that may follow
    function prepare(msg, f) {
        picture("file", f.name || "attachment")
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
        if (active) return
        if (path) go(item)
        else waiting = item
    }
    function go(item) { if (path) carry(item, { "text/uri-list": FilePath.url(path) + "\r\n" }) }
    // The button let go before the drag began (a click, or the file still being written): nothing goes
    function stop(item) {
        if (waiting === item) waiting = null
        release(item)
    }
}
