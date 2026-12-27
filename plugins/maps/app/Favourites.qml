import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// The places you saved and your Places with a centre, from lib/favourites.py (its fields there), kept as the disk has them:
// also what the Hub's sync brings. `list` is in the user's own
// order (move), by name until there is one.
Item {
    id: root
    required property QtObject lookup
    property var list: []
    property bool loaded: false
    property bool seen: false           // the list is there, if only as it was the last time: the first frame has its rows
    property bool known: loaded         // or can't be read, so nothing waits for them for ever
    property var then: null             // what waits for it to be known: a key pressed as the window opens
    onKnownChanged: if (known && then) { const run = then; then = null; Qt.callLater(run) }
    property string last: ""            // the key of the one picked last: two may be at one point

    signal failed(string why)
    signal routesRead(var routes)       // the saved routes, which the same watch tells (SavedRoutes); null when it can't

    // Home and Work (lib/homework.py), or null while they have no address; the sidebar's rows have one to give it by then
    function usual(which) { return list.find(f => f.which === which) || null }
    readonly property var kinds: [{ which: "home", name: "Home", glyph: "house" }, { which: "work", name: "Work", glyph: "briefcase" }]
    readonly property var rows: !seen ? list : kinds.map(k => usual(k.which) || Object.assign({ empty: true }, k)).concat(list.filter(f => !f.which))
    // place: Lookup's or a favourite. move: where there is an address already, which the user has seen
    function giveAddress(which, place, move, then) {
        const lines = place.full && place.full.length ? place.full : place.address || [], text = lines.join(", ")
        run(["address", which], then, { lat: place.lat, lng: place.lng, address: text || place.name, move: move })
    }
    function takeAddress(which, then) { run(["noaddress", which], then) }
    function back(undo) { run(["back"], null, undo) }

    // The one a place on the card is, or null: the one picked, else a saved one before a Place
    function of(p) {
        if (!p) return null
        const here = list.filter(f => lookup.same(f, p))
        return here.find(f => f.key === last) || here.find(f => f.saved) || here[0] || null
    }
    // A favourite as a place for the card, without what is only a favourite's
    function bare(f) {
        const p = Object.assign({}, f)
        for (const k of ["key", "saved", "place", "note", "radius", "created", "updated", "which", "words", "order"]) delete p[k]
        return p
    }
    // Moved at once here, and then on the disk: until the last move is there, what is read is from before it
    property int moves: 0               // on their way
    property var told: null             // the list as last read
    function move(key, after) {
        const own = list.filter(f => !f.which), f = own.find(f => f.key === key)
        if (!f || key === after) return
        own.splice(own.indexOf(f), 1)
        own.splice(after ? own.findIndex(f => f.key === after) + 1 : 0, 0, f)
        if (!moves) told = list
        moves++
        list = list.filter(f => f.which).concat(own.map((f, i) => Object.assign({}, f, { order: i })))
        cli.run(["move", key].concat(after ? [after] : []), (d, error) => {
            moves--
            take(d ? d.all : told)
            if (!d) failed(error || "Something went wrong.")
        })
    }
    function take(all) {
        told = all
        if (moves) return
        const text = JSON.stringify(all)
        if (!seen || text !== JSON.stringify(list)) list = all
        seen = loaded = true
    }
    function run(args, then, input, failing) {
        cli.run(args, (d, error) => {
            if (!d) { failed(error || "Something went wrong."); if (failing) failing(); return }
            take(d.all)
            if (then) then(d)
        }, input === undefined ? undefined : JSON.stringify(input))
    }
    // A place of Lookup's under a name, icon and note; or { key, … } of one saved, with what changes
    function save(place, then, failing) { run(["save"], then, place, failing) }
    function remove(f, then) { run(["remove", f.key], then) }
    function makePlace(f, then) { run(["place", f.key], then) }
    function unmakePlace(name, previous) { run(["unplace", name, previous]) }

    // Those a search's words are in the name of, Home and Work by their other names too (koti); exact: whose name they are
    function named(words, exact) {
        const w = words.toLowerCase()
        return list.filter(f => exact ? [f.name.toLowerCase()].concat(f.words || []).includes(w)
                                      : f.name.toLowerCase().includes(w) || (f.words || []).some(n => n.startsWith(w)))
    }

    // The list as it was, shown until favourites.py (which writes it) has said what it is: that takes longer than the window does (#6049)
    FileView {
        id: before
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/maps/favourites.json"
        blockLoading: true
        printErrors: false              // none before the first
        onLoaded: {
            if (root.seen) return
            try {
                const all = JSON.parse(text())
                if (!all.every(f => f && typeof f.key === "string" && typeof f.name === "string" && typeof f.lat === "number" && typeof f.lng === "number")) return
                root.list = all
                root.seen = true
            } catch (e) { console.warn("Maps: favourites.json can't be read: " + e) }
        }
    }

    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/favourites.py"]
    AppCli { id: cli; command: root.command }
    Process {
        id: watch
        running: true
        command: root.command.concat(["watch"])
        stdout: SplitParser { onRead: line => { try { const d = JSON.parse(line); if (Array.isArray(d)) root.take(d); else root.routesRead(d.routes) } catch (e) { console.warn("Maps: favourites: " + e) } } }
        onExited: { root.known = true; root.routesRead(null); again.restart() }
    }
    Timer { id: again; interval: 5000; onTriggered: watch.running = true }
}
