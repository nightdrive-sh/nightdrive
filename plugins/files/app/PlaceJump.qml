import QtQuick
import qs.kit
import "Format.js" as Format

// ⌘K (#5820): the sidebar's places (folders, bookmarks, disks, the trash), then the folders this window has been in
// lately. Each with the folder it is in, as two of a name are told apart by it.
AppGoTo {
    id: root
    required property var app               // FilesWindow
    readonly property int recentMax: 8
    placeholder: "Go to a place or a recent folder"
    places: () => {
        const rows = app.places.entries.map(e => ({ text: e.name, glyph: e.glyph, line: !!e.gap, place: e,
                                                    detail: e.kind === "trash" ? (e.count ? String(e.count) : "") : e.path ? within(e.path) : "not mounted" }))
        const known = app.places.entries.map(e => e.path).concat(app.trashShown ? [] : [app.path])
        // The newest first; "" in the history is the trash
        const recent = app.history.slice().reverse().filter((p, i, all) => p && all.indexOf(p) === i && known.indexOf(p) < 0)
        return rows.concat(recent.slice(0, recentMax).map(p => ({ text: p === "/" ? p : p.split("/").pop(), glyph: "folder", detail: within(p),
                                                                  section: "Recent", folder: p })))
    }
    function within(p) {
        const up = p === "/" || p === app.home ? "" : Format.parent(p)
        return up === app.home ? "~" : up.startsWith(app.home + "/") ? "~" + up.slice(app.home.length) : up
    }
    onPicked: row => {
        if (app.claudeCovers) app.showClaude(false)
        if (row.folder) app.go(row.folder, "")
        else {
            const i = app.places.entries.findIndex(e => e.kind === row.place.kind && e.path === row.place.path && e.name === row.place.name)
            if (i >= 0) app.sideIndex = i
            app.goEntry(row.place)
        }
        app.toList()
    }
}
