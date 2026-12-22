import QtQuick
import qs.kit

// A message's own menu in the thread (#5670): its … button, or a right click on it where nothing nearer has a menu (an
// address, a link, an attachment): Add Note, and its source. A right click on a note: Edit and Delete. One per Thread, as
// AddressMenu, since AppMenu draws in the window it is in.
Item {
    id: root
    required property QtObject c
    required property var thread        // Thread.qml

    function at(item, pos, rows) {
        spot.parent = item
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, rows)
    }
    function message(item, pos, msg) {
        const source = { text: "View Source", glyph: "file-code", keys: "⌘⌥U", run: () => thread.source(msg) }
        at(item, pos, msg.draft ? [source] : [{ text: "Add Note", glyph: "sticky-note", keys: "i", run: () => thread.pick.write(msg.id) }, source])
    }
    function note(item, pos, n) {
        at(item, pos, [{ text: "Edit Note", glyph: "pencil", keys: "⏎", run: () => thread.pick.write(n.message, n.id) },
                       { text: "Delete Note", glyph: "trash-2", keys: "d", line: true, run: () => thread.pick.remove(n.id) }])
    }
    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 220
        onPicked: item => item.run()
    }
}
