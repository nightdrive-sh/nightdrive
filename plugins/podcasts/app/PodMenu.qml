import QtQuick
import qs.kit

// The menus: an episode's (its ⋯, a right click, m) and a podcast's in the sidebar. Each row does what its key does.
Item {
    id: root
    required property QtObject c
    required property var win
    property var of: null
    readonly property var acts: win.acts

    function episode(e, item, at) {
        if (!e) return
        of = e
        const queued = acts.place(e) > 0, file = win.downloads.state(e.id), current = !!win.store.now && win.store.now.id === e.id
        const rows = current ? [] : [{ id: "first", text: "Play Next", glyph: "skip-forward", keys: "⇧Q" },
                                     { id: "queue", text: queued ? "Remove from Up Next" : "Add to Up Next", glyph: queued ? "x" : "list-plus", keys: "Q" }]
        rows.push({ id: "mark", text: e.played ? "Mark as Not Played" : "Mark as Played", glyph: e.played ? "undo-2" : "check", keys: "E" })
        rows.push({ id: "download", text: file === "here" ? "Remove Download" : file ? "Stop Downloading" : "Download", glyph: file === "here" ? "trash-2" : file ? "x" : "arrow-down-to-line", keys: "W" })
        rows.push({ id: "podcast", text: "Go to " + e.podcast, glyph: "podcast", line: true })
        if (/^https?:/i.test(e.link || "")) rows.push({ id: "link", text: "Open Its Web Page", glyph: "external-link" })
        menu.openAt(item, at, rows)
    }
    function podcast(p, item, at) {
        of = p
        const rows = []
        if (/^https?:/i.test(p.link || "")) rows.push({ id: "link", text: "Open Its Web Page", glyph: "external-link" })
        rows.push({ id: "end", text: "Unsubscribe", glyph: "x", keys: "D", line: rows.length > 0 })
        menu.openAt(item, at, rows)
    }
    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 270
        onPicked: item => {
            const e = root.of
            switch (item.id) {
            case "first": root.acts.queueUp([e], true); break
            case "queue": root.acts.toggleQueued([e]); break
            case "mark": root.acts.mark([e]); break
            case "download": root.acts.download(e); break
            case "podcast": root.win.openPodcastOf(e); break
            case "link": Qt.openUrlExternally(e.link); break
            case "end": root.acts.subscribe(e); break
            }
        }
    }
}
