import QtQuick
import Quickshell
import qs

// Maps' part of the launcher (plugin-parts lists it while the plugin is on): the root search finds your favourites by name and
// address and your saved routes by name (rootRows), and a last row, Search Maps, takes what was typed to a page of its own, where places and addresses come
// as one types. Only there does anything go to the search service (Photon): the root search's words are seldom a place's, and
// stay here. Enter opens a place in Maps' window. Settings › Launcher › Include Maps favourites turns both off in the root search.
// Launcher.qml asks it like its own level files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: m
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    readonly property string cmdPath: Qt.resolvedUrl("bin/maps").toString().replace(/^file:\/\//, "")
    property var favourites: []               // as `maps favourites --json` gives them
    property var routes: []                   // as `maps routes --json` does
    property var found: null                  // the page's: { query, places, error }
    readonly property bool on: launcher !== null && launcher.prefs.maps !== false

    readonly property var levels: ["mapsearch"]
    readonly property var titles: ({ mapsearch: "Maps › Search" })
    readonly property var parents: ({ mapsearch: "root" })

    function opened() { found = null; if (on) { favProc.running = true; routeProc.running = true } }
    function entered(level) {}
    function footer(level, query) {
        return (launcher.results[launcher.selIndex] || {}).kind === "mapplace" ? "Enter: open in Maps  ·  Shift+Enter: copy the address" : ""
    }

    // A row of a place, whole: the window shows it from what is here
    function row(p) {
        return { kind: "mapplace", name: p.name, glyph: p.glyph || "map-pin", sub: [p.kind, p.brief].filter(t => t).join(" · ") || undefined, place: p }
    }
    function rootRows() {
        const search = { item: { kind: "mapsearch", name: "Search Maps", glyph: "map", from: "Maps", chevron: true }, text: "Search Maps",
                         extra: "place address map find" }
        if (!on) return [search]
        return [search].concat(favourites.map(f => ({ item: Object.assign(row(f), { from: "Maps", footer: "Enter: open in Maps" }), text: f.name, extra: (f.full || f.address || []).concat(f.words || []).join(" ") })),
            routes.map(r => ({ item: { kind: "maproute", name: r.name, glyph: "route", from: "Maps", sub: "Saved route", value: r.key, footer: "Enter: open the route in Maps" }, text: r.name, extra: "route directions" })))
    }
    function rootTail(q) {
        const typed = launcher.query.trim()
        if (!on || typed.length < 3) return []
        return [{ kind: "mapsearch", name: "Search Maps for “" + typed + "”", glyph: "map", value: typed, from: "Maps", footer: "Enter: search places and addresses" }]
    }

    function items(level, q) {
        if (level !== "mapsearch") return []
        const typed = launcher.query.trim()
        if (typed.length < 2) return launcher.hint("Type a place or address")
        if (!found || found.query !== typed) return launcher.hint("Searching…")
        if (found.error) return launcher.hint(found.error)
        return found.places.length ? found.places.map(row) : launcher.hint("Nothing found")
    }

    function activate(it) {
        if (it.kind === "mapsearch") {
            if (it.value) launcher.search("mapsearch", it.value); else launcher.go("mapsearch")
            return true
        }
        if (it.kind === "maproute") {
            launcher.open = false
            Quickshell.execDetached([cmdPath, "routes", "open", it.value])
            return true
        }
        if (it.kind !== "mapplace") return false
        launcher.open = false
        Quickshell.execDetached([cmdPath, "show", JSON.stringify(it.place)])
        return true
    }
    function shiftActivate(it) {
        if (it.kind !== "mapplace") return
        const p = it.place, lines = p.full && p.full.length ? p.full : p.address || []
        const text = lines.length ? lines.join(", ") : p.lat.toFixed(5) + ", " + p.lng.toFixed(5)
        launcher.open = false
        Quickshell.execDetached(["sh", "-c", 'printf %s "$1" | wl-copy; notify-send -e -a Maps -t 1500 "Copied" "$1"', "_", text])
    }

    // One request once the typing rests, as Photon's fair use asks
    Connections {
        target: m.launcher
        function onQueryChanged() { if (m.launcher.level === "mapsearch") delay.restart() }
    }
    Timer { id: delay; interval: 350; onTriggered: m.search() }
    function search() {
        const q = launcher.query.trim()
        if (launcher.level !== "mapsearch" || q.length < 2 || searchProc.running || found && found.query === q) return
        searchProc.environment = { "MAPS": cmdPath, "Q": q }
        searchProc.running = true
    }
    Sh {
        id: searchProc
        script: '"$MAPS" search --json --limit 12 -- "$Q"'
        onResult: text => {
            const asked = environment.Q
            let places = null
            if (exitCode === 0) try { places = JSON.parse(text) } catch (e) {}
            m.found = { query: asked, places: places || [], error: places ? "" : text.trim().split("\n").pop() || "Search failed" }
            if (m.launcher.query.trim() !== asked) m.search()        // typed on meanwhile
        }
    }
    Sh {
        id: favProc
        command: [m.cmdPath, "favourites", "--json"]
        onResult: text => { try { m.favourites = JSON.parse(text) } catch (e) { m.favourites = [] } }
    }
    Sh {
        id: routeProc
        command: [m.cmdPath, "routes", "--json"]
        onResult: text => { try { m.routes = JSON.parse(text) } catch (e) { m.routes = [] } }
    }
}
