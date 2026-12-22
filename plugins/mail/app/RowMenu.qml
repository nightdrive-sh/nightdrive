import QtQuick
import qs
import qs.kit
import "refs.js" as Refs

// A right click on a thread in the list (#4296): the list's own actions with their keys, View Source and Copy Message ID last
// (Reply, Forward, Archive, Trash, Spam, read, Move to Folder). ⌘C in the list with no text selected copies as its last
// row does (MailKeys.qml).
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
        about = ids(ts)
        spot.parent = row
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, items(ts))
    }
    // The threads the menu was opened on: a read of the list while it is open may take one away, and then no row acts on
    // the one that came in its place
    property string about: ""
    function ids(ts) { return ts.map(t => t.thread).join(" ") }
    function items(ts) {
        const unread = ts.every(t => t.tags.indexOf("unread") >= 0)
        const many = ts.length > 1
        // Reply and Forward answer the open thread's messages, as r and f do: not offered for a selection
        const write = many ? [] : [
            { text: "Reply", glyph: "reply-all", keys: "r", run: () => win.compose("all") },
            { text: "Reply to Sender", glyph: "reply", keys: "⇧R", run: () => win.compose("reply") },
            { text: "Forward", glyph: "forward", keys: "f", run: () => win.compose("forward") },
            { text: "Add Note", glyph: "sticky-note", keys: "i", run: () => win.writeNote() }
        ]
        const here = ops.hereDir()
        // Groups of a kind with a line between them (the kit's rule, #5139): writing, then where the thread goes and how
        // it stands, then what only looks or copies, and last, apart, what takes it out of sight (Spam, the trash)
        const line = rows => { if (rows.length) rows[0].line = true; return rows }
        // In Archive, a does nothing; in Trash, d deletes for good (it asks first)
        const sort = (here === "Archive" ? [] : [{ text: "Archive", glyph: "archive", keys: "a", run: () => ops.archive() }]).concat([
            { text: "Move to Folder", glyph: "folder-input", keys: "m", run: () => win.menus.moveMenu() },
            { text: unread ? "Mark Read" : "Mark Unread", glyph: unread ? "mail-open" : "mail", keys: "u", run: () => ops.toggleRead() }
        ])
        // View Source takes one thread
        const look = (many ? [] : [{ text: "View Source", glyph: "file-code", keys: "⌘⌥U", run: () => win.viewSource() }]).concat([
            { text: many ? "Copy Message IDs" : "Copy Message ID", glyph: "copy", keys: "⌘C", run: () => copy(win.targets()) }
        ])
        const away = [
            { text: here === "Spam" ? "Not Spam" : "Spam", glyph: "ban", keys: "!", run: () => ops.spam() },
            { text: here === "Trash" ? "Delete for Good…" : "Move to Trash", glyph: "trash-2", keys: "d", run: () => ops.trash() }
        ]
        return write.length ? write.concat(line(sort), line(look), line(away)) : sort.concat(line(look), line(away))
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
        maxRows: 12          // all of them in sight: Move to Trash is the last
        onPicked: item => { if (root.ids(win.targets()) === root.about) item.run(); else win.say("The list changed: nothing was done") }
    }
}
