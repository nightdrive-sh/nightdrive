import QtQuick
import qs
import qs.kit
import "refs.js" as Refs

// A right click on a thread in the list (#4296): Copy Message ID first, then the list's own actions with their keys
// (Reply, Forward, Archive, Trash, Spam, read, Move to Folder). ⌘C in the list with no text selected copies as its first
// row does (ListKeys.qml).
// Copy Message ID copies the same line a drag out of the window gives (refs.js, OutDrag.qml, #3611): subject, sender,
// date and thread id, which Claude reads the mail by with mail_thread, so pasted into Ask Claude or a task it can be
// asked about ("remind me of this on Friday"). The rows act on what the keys would: the selected threads when the
// click is on one of them, else the clicked thread, which opens as a left click would. The Menu key (or ⇧F10) opens it
// from the keyboard.
Item {
    id: root
    required property var win
    required property var ops                // Actions.qml

    function day(ts) { return ts ? Regional.format(new Date(ts * 1000), "short") : "" }

    // row: the ThreadRow clicked; pos: the click in its coordinates
    function at(row, index, pos) {
        if (!win.isPicked(win.threads[index])) win.open(index)
        win.list.forceActiveFocus()
        show(row, pos)
    }
    // The Menu key or ⇧F10: under the open thread's row, for the threads the keys act on
    function atCurrent() {
        const row = win.list.itemAtIndex(win.current)
        if (row) show(row, Qt.point(40, row.height))
    }
    function show(row, pos) {
        const ts = win.targets()
        if (!ts.length) return
        spot.parent = row
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, items(ts))
    }
    function items(ts) {
        const unread = ts.every(t => t.tags.indexOf("unread") >= 0)
        const many = ts.length > 1
        // Reply and Forward answer the open thread's messages, as r and f do: not offered for a selection
        const write = many ? [] : [
            { text: "Reply", glyph: "reply-all", detail: "r", run: () => win.compose("all") },
            { text: "Reply to Sender", glyph: "reply", detail: "⇧R", run: () => win.compose("reply") },
            { text: "Forward", glyph: "forward", detail: "f", run: () => win.compose("forward") }
        ]
        return [
            { text: many ? "Copy Message IDs" : "Copy Message ID", glyph: "copy", detail: "⌘C", run: () => copy(win.targets()) },
        ].concat(write, [
            { text: "Archive", glyph: "archive", detail: "a", run: () => ops.archive() },
            { text: "Move to Trash", glyph: "trash-2", detail: "d", run: () => ops.trash() },
            { text: ops.hereDir() === "Spam" ? "Not Spam" : "Spam", glyph: "ban", detail: "!", run: () => ops.spam() },
            { text: unread ? "Mark Read" : "Mark Unread", glyph: unread ? "mail-open" : "mail", detail: "u", run: () => ops.toggleRead() },
            { text: "Move to Folder", glyph: "folder-input", detail: "m", run: () => win.menus.moveMenu() }
        ])
    }
    // A thread opened by the click is marked read a moment later: Mark Read becomes Mark Unread then, as u would do
    Connections {
        target: root.win
        function onThreadsChanged() {
            if (!menu.shown || !root.win.targets().length) return
            const at = menu.current             // new items put the keys' place back on the first row
            menu.items = root.items(root.win.targets())
            menu.current = at
        }
    }
    // One line, as it is, or a line each; without the drag's trailing space, which is for words typed after a drop
    function copy(ts) {
        clip.copy(Refs.text(ts.map(t => Refs.thread(t, day(t.timestamp)))).replace(/ $/, ""))
        win.say(ts.length > 1 ? ts.length + " message IDs copied" : "Message ID copied")
    }

    Item { id: spot; width: 1; height: 0 }
    ClipCopy { id: clip }
    AppMenu {
        id: menu
        c: win.look
        search: false
        menuWidth: 260
        onPicked: item => item.run()
    }
}
