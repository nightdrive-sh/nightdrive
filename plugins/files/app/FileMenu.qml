import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit
import "FileMenu.js" as Rows

// A right click in Files (#4324): the kit's AppMenu at the pointer, as Mail's thread menu (#4296). On a file or folder
// it acts on what the keys would: a right click on a marked one keeps the marks, on another picks it alone (the marks
// cleared), as Finder does. On the free space (under the rows, the grid's gaps, an empty folder) it offers what is made
// or done in the folder on show. Which rows apply is FileMenu.js's; each runs the same function as its key (FileKeys),
// so there is no second way to do a thing. Esc or a click outside closes it and the keys go back to the list.
// The list, the grid and the window's own column call at() and atSpace(); FilesWindow only places it.
Item {
    id: root
    required property var app

    // row: the row or tile clicked, index its place in app.rows, pos the click in its coordinates
    function at(row, index, pos) {
        const a = app, f = a.rows[index]
        if (!f) return
        if (a.marks[f.path] !== true) a.marks = ({})
        a.current = index
        a.toList()
        show(row, pos, "files")
    }
    // view: the list, grid or column clicked; at: the click in the window's (scenePosition). A handler declared in a
    // view goes to its content item, whose own coordinates were a line of tiles off in the grid: the window's aren't
    function atSpace(view, at) {
        if (menu.shown) return       // the row's own handler opened it a moment ago: the click came through to the view
        app.toList()
        show(view, view.mapFromItem(null, at.x, at.y), "space")
    }

    // The Menu key or ⇧F10 (FileKeys): under the picked row for what the keys act on, else the folder's at the top
    function atCurrent() {
        const v = app.view
        const row = v && app.current >= 0 ? v.itemAtIndex(app.current) : null
        if (row) show(row, Qt.point(40, row.height), "files")
        else if (v) show(v, Qt.point(40, 8), "space")
    }

    property string kind: ""               // "files" or "space": what the menu is for, to read its rows again
    function show(item, pos, k) {
        kind = k
        const items = list()
        if (!items.length) return
        spot.parent = item
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, items)
        probe.running = true                 // whether Paste belongs: once known, the rows again
    }
    function state() {
        const a = app
        const one = a.picked && a.selection().length === 1 ? a.picked : null
        return {
            trash: a.trashShown, archive: a.inArchive, searching: a.searching, picker: !!a.pickRequest,
            clipFiles: clipFiles || a.clip.cut.length > 0, bookmarked: !!one && one.dir && a.places.bookmarked(one.path),
            backup: a.versions.configured, sortBy: a.sortBy, reversed: a.reversed, hidden: a.showHidden, empty: a.rows.length === 0
        }
    }
    function list() {
        const a = app
        if (kind === "space") return Rows.space(state())
        const rs = a.marked.length ? a.marked : a.picked ? [a.picked] : []
        return rs.length ? Rows.files(rs, state()) : []
    }
    function again() {
        if (!menu.shown) return
        const was = menu.current             // new items put the keys' place back on the first row
        menu.items = list()
        menu.current = Math.min(was, menu.items.length - 1)
    }

    // Files on the clipboard, last seen: read again at each opening (Clip reads it the same way when it pastes)
    property bool clipFiles: false
    Process {
        id: probe
        command: ["wl-paste", "--list-types"]
        stdout: StdioCollector {
            onStreamFinished: {
                const t = text.split("\n")
                const has = t.indexOf("x-special/gnome-copied-files") >= 0 || t.indexOf("text/uri-list") >= 0
                if (has === root.clipFiles) return
                root.clipFiles = has
                root.again()
            }
        }
    }

    function run(id) {
        const a = app, acts = a.acts
        if (id.startsWith("sort:")) { a.sortOn(id.slice(5)); return }
        switch (id) {
        case "open": a.openPicked(); break
        case "openApp": a.openPicked(true); break
        case "extract": a.extractPicked(); break
        case "look": a.openPicked(false, true); break
        case "openWith": a.openWith.start(); break
        case "quickLook": a.quick.toggle(); break
        case "copy": acts.copy(false); break
        case "cut": acts.copy(true); break
        case "paste": acts.paste(); break
        case "pasteInto": if (a.picked && a.picked.dir) a.clip.paste(a.picked.path); break
        case "rename": acts.askRename(); break
        case "compress": a.compress.ask(); break
        case "mail": a.mailFiles.send(); break
        case "print": a.printing.ask(); break
        case "bookmark": acts.toggleBookmark(); break
        case "copyPath": copyPaths(a.selection()); break
        case "versions": a.versions.ask(); break
        case "folderVersions": a.versions.askFolder(); break
        case "info": a.info.ask(); break
        case "trash": acts.trashPicked(); break        // asks first, as d does
        case "restore": acts.restorePicked(); break
        case "delete": acts.askDelete(); break
        case "empty": acts.askEmpty(); break
        case "newFile": acts.askNew(false); break
        case "newFolder": acts.askNew(true); break
        case "terminal": acts.openTerminal(); break
        case "hidden": a.showHidden = !a.showHidden; break
        }
    }
    // The paths as text, a line each: for a terminal, a chat or Claude (c copies the files themselves)
    function copyPaths(ps) {
        if (!ps.length) return
        clip.copy(ps.join("\n"))
        app.say(ps.length > 1 ? ps.length + " paths copied" : "Path copied")
    }

    Item { id: spot; width: 1; height: 0 }
    ClipCopy { id: clip }
    AppMenu {
        id: menu
        c: root.app.look
        search: false
        menuWidth: 260
        // Every row in sight: the window's height, less the card's padding and a heading or two
        maxRows: Math.max(6, Math.floor((root.app.height - 90) / rowHeight))
        onPicked: item => root.run(item.id)
    }
}
