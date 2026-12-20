import QtQuick
import qs.kit

// A right click in the library (#5455), as Files' menu: on a marked row it is about the marked ones, on another it picks
// that one alone (the marks let go). A print's: open, print, Group…, Move to group (a list of the groups, in the menu's
// place), out of its group, rename, to the trash; a group's row: open, rename, Ungroup. Each row does what its key does.
// Two or more, or a group's row, can be joined into one print (#5495, JoinPrints).
Item {
    id: root
    required property var app               // the window: openPrint(), toList()
    required property var store
    required property var marks             // LibraryMarks
    required property var actions
    required property var groups            // GroupActions
    required property var library           // LibraryView: printMarked()
    required property var joiner            // JoinPrints

    property var rows: []                   // what the menu is about: prints, or one group's row
    readonly property bool shown: menu.shown

    // row: the delegate clicked, p its print or group, pos the click in the row's coordinates
    function at(row, p, pos) {
        if (marks.count && marks.has(p)) rows = marks.prints
        else { marks.clear(); rows = [p] }
        store.picked = p.id
        app.toList()
        spot.parent = row
        spot.x = pos.x - 24                 // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.title = ""
        menu.open(spot, items())
    }
    function items() {
        const one = rows.length === 1 ? rows[0] : null
        if (one && one.kind === "group") return [
            { id: "open", text: "Open", glyph: "folder-open", keys: "⏎" },
            { id: "rename-group", text: "Rename group", glyph: "pencil", keys: "r", line: true },
            { id: "join", text: "Join into one print", glyph: "combine", note: "Its prints go to the trash: Undo brings them back" },
            { id: "ungroup", text: "Ungroup", glyph: "ungroup", keys: "⌘⇧G", note: "Its " + one.parts.length + " prints stay in the library" }]
        const ps = groups.prints(rows)
        const inGroups = ps.filter(p => p.group).map(p => p.group)
        const others = store.groupNames.filter(g => ps.some(p => p.group !== g))
        return (one ? [{ id: "open", text: "Open", glyph: "file-box", keys: "⏎" }, { id: "print", text: "Print", glyph: "printer", keys: "p" }]
                    : [{ id: "print", text: "Print " + ps.length + " together", glyph: "printer", keys: "p" }])
            .concat([{ id: "group", text: "Group…", glyph: "group", keys: "⌘G", line: true }],
                    others.length ? [{ id: "move", text: "Move to group", glyph: "folder-input", opens: true }] : [],
                    inGroups.length ? [{ id: "out", text: inGroups.every(g => g === inGroups[0]) ? "Take out of " + inGroups[0] : "Take out of their groups", glyph: "folder-output", keys: "⌘⇧G" }] : [],
                    one ? [{ id: "rename", text: "Rename", glyph: "pencil", keys: "r", line: true }]
                        : [{ id: "join", text: "Join into one print", glyph: "combine", line: true }],
                    [{ id: "trash", text: "Move to the trash", glyph: "trash-2", keys: "d", line: !one }])
    }
    function groupItems() {
        const ps = groups.prints(rows)
        return store.groupNames.filter(g => ps.some(p => p.group !== g))
            .map(g => ({ id: "to", group: g, text: g, glyph: "folder", detail: String(store.prints.filter(p => p.group === g).length) }))
    }
    function run(item) {
        const one = rows.length === 1 ? rows[0] : null
        switch (item.id) {
        case "open": if (one.kind === "group") store.openGroup(one.name); else app.openPrint(one.id); break
        case "print": if (one) actions.printIt(one, null); else { marks.only(groups.ids(rows)); library.printMarked() } break
        case "group": groups.group(rows); break
        case "move": menu.title = "Move to group"; menu.turn(groupItems()); break
        case "to": groups.moveTo(rows, item.group, false); break
        case "out": groups.takeOut(rows); break
        case "rename": actions.rename(one); break
        case "rename-group": groups.rename(one.name); break
        case "ungroup": groups.ungroup(one.name); break
        case "join": joiner.start(rows, spot); break
        case "trash": if (one) actions.trash(one); else actions.trashAll(rows); break
        }
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.app.look
        search: false
        menuWidth: 280
        backable: items.length > 0 && items[0].id === "to"
        onPicked: item => root.run(item)
        onWentBack: { menu.title = ""; menu.turn(root.items()) }
        onClosed: root.app.toList()
    }
}
