import QtQuick
import qs.kit

// A right click on a part of the path at the top (PathHeader, #5405): the kit's AppMenu under that part, for the folder
// it stands for, not the one on show. Copy Path first (home's ~ and the root / give their real paths), then what the
// folder menus already offer for a folder: a terminal in it and its bookmark. A part inside an archive looked into
// isn't on disk: only its path, as the archive names it.
Item {
    id: root
    required property var app
    property string path: ""             // the part clicked

    function show(item, at) {
        path = at
        const a = app
        const inside = !!a.archive.file && at.startsWith(a.archive.file + "/")
        const onDisk = !inside && at !== a.archive.file
        const items = [{ id: "copyPath", text: "Copy Path", glyph: "clipboard-copy", keys: "" }]
        if (onDisk) {
            items.push({ id: "terminal", text: "Open Terminal Here", glyph: "square-terminal", keys: "", line: true })
            items.push(a.places.bookmarked(at) ? { id: "bookmark", text: "Remove Bookmark", glyph: "bookmark-minus", keys: "" }
                                               : { id: "bookmark", text: "Bookmark", glyph: "bookmark", keys: "" })
        }
        spot.parent = item
        spot.x = -24                     // AppMenu shows 24 px right of its anchor: the card's edge at the part's
        spot.y = item.height + 4
        menu.open(spot, items)
    }
    function run(id) {
        const p = path
        if (!p) return
        switch (id) {
        case "copyPath": clip.copy(p); app.say("Path copied: " + p); break
        case "terminal": app.acts.openTerminal(p); break
        case "bookmark": app.acts.toggleBookmark(p); break
        }
    }

    Item { id: spot; width: 1; height: 0 }
    ClipCopy { id: clip }
    AppMenu {
        id: menu
        c: root.app.look
        search: false
        menuWidth: 240
        onPicked: item => root.run(item.id)
    }
}
