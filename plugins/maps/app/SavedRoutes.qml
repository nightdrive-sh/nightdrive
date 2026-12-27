import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// The routes saved with a name (#6083), from lib/savedroutes.py (their fields in lib/routestore.py), kept as the disk has them, by name.
// What changes there, by the Hub too, comes through Favourites, whose watch looks at the same folder.
Item {
    id: root
    required property QtObject favourites
    property var list: []
    property bool loaded: false
    property var then: null             // what waits for the list: a route asked for as the window opens
    onLoadedChanged: if (loaded && then) { const run = then; then = null; Qt.callLater(run) }
    signal failed(string why)

    // Each with a glyph and a line of its own, as the lists have places
    function row(d) {
        const stops = d.places.length - 2
        return Object.assign({}, d, { glyph: "route", kind: "Saved route", brief: stops ? stops + (stops > 1 ? " stops" : " stop") : "" })
    }
    function take(all, last) {
        if (!Array.isArray(all) || !all.every(d => d && typeof d.key === "string" && typeof d.name === "string" && Array.isArray(d.places))) return
        const rows = all.map(row)
        if (JSON.stringify(rows) !== JSON.stringify(list)) list = rows
        if (!last) loaded = true
    }
    Connections { target: root.favourites; function onRoutesRead(all) { if (all) root.take(all); else root.loaded = true } }

    function find(which) { const w = which.trim().toLowerCase(); return list.find(d => d.key === which) || list.find(d => d.name.toLowerCase() === w) || null }
    function named(words) { const w = words.toLowerCase(); return list.filter(d => d.name.toLowerCase().includes(w)) }

    function run(args, then, input, failing) {
        cli.run(args, (d, error) => {
            if (!d) { failed(error || "Something went wrong."); if (failing) failing(); return }
            take(d.all)
            if (then) then(d)
        }, input === undefined ? undefined : JSON.stringify(input))
    }
    // given: a route as Route tells it, with its name; with a key, that one changed
    function save(given, then, failing) { run(["save"], then, given, failing) }
    function remove(key, then) { run(["remove", key], then) }
    AppCli { id: cli; command: ["python3", Quickshell.shellDir + "/../lib/savedroutes.py"] }

    // As they were the last time, for the first frame (Favourites' `before`)
    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/maps/routes.json"
        blockLoading: true
        printErrors: false              // none before the first
        onLoaded: { if (!root.loaded) try { root.take(JSON.parse(text()).routes, true) } catch (e) { console.warn("Maps: routes.json can't be read: " + e) } }
    }
}
