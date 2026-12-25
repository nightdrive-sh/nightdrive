import QtQuick
import qs.kit

// The way from one place to another (lib/valhalla.py): its ends, how it is gone and what was found. An end is a place of
// Lookup's or a favourite. While one is picked (picking), the search, a favourite and a click on the map give it (take) instead
// of showing the place. Open with nothing to pick, it always has both ends.
Item {
    id: root
    required property QtObject lookup
    property bool open: false
    property string picking: ""         // "from", "to", or "": both are known
    property var from: null
    property var to: null
    property string mode: "car"
    readonly property var modes: Prefs.modes

    property var routes: []             // [{ seconds, metres, via, toll, ferry, line, box, steps }], Valhalla's best first
    property int index: 0               // the one picked
    property int step: -1               // the step of it looked at, -1: the whole way
    property string trouble: ""
    readonly property bool busy: wait.running || asker.busy
    readonly property var way: routes[index] || null
    property bool still: false          // found again after a restart: the map stays where it was

    signal found()                      // the way there, to be shown whole
    signal pick()                       // an end is to be picked

    // To a place, or with none, to one picked first; from `start`, or the end there was, if any
    function begin(p, start) {
        if (!open) {
            from = null; to = null
            if (Prefs.mode) mode = Prefs.mode       // the settings' own; without one, the mode used last
        }
        open = true
        // A point just clicked, whose card hadn't its address yet: it is asked for here
        const bare = p && !p.id && !p.kind && /^-?\d+\.\d{5}, -?\d+\.\d{5}$/.test(p.name)
        if (p) { to = bare ? spot({ lat: p.lat, lng: p.lng }) : p; name("to") }
        if (start) from = start
        if (from && to && same(from, to)) from = null
        ask()
        next()
    }
    function choose(end) { open = true; picking = end; pick() }
    // The end being picked. False when it is the other end's place, which leads nowhere
    function take(p) {
        const end = picking, other = end === "from" ? to : from
        if (!end || other && same(p, other)) return false
        root[end] = p
        name(end)
        ask()
        next()
        return true
    }
    function next() {
        picking = !to ? "to" : !from ? "from" : ""
        if (picking) pick()
    }
    // Leaves the picking: the ends stay as they were, and without both there is no way to show
    function cancel() { if (from && to) picking = ""; else close() }
    function close() { open = false; picking = ""; from = null; to = null; ask() }
    function swap() {
        if (!from || !to) return
        const f = from
        from = to; to = f
        ask()
    }
    function go(how) { if (how === mode || !modes.includes(how)) return; mode = how; ask() }
    function turnMode() { go(modes[(modes.indexOf(mode) + 1) % modes.length]) }
    function show(i) { if (routes[i]) { index = i; step = -1; found() } }
    function same(a, b) { return a.lat.toFixed(5) === b.lat.toFixed(5) && a.lng.toFixed(5) === b.lng.toFixed(5) }

    // What a click on the map gives (MapView's asked), as a place: its address comes after (name)
    function spot(at) {
        return { id: at.id || "", name: at.name || at.lat.toFixed(5) + ", " + at.lng.toFixed(5), unnamed: !at.name, glyph: "map-pin", kind: "",
                 brief: "", address: [], lat: at.lat, lng: at.lng, zoom: 16 }
    }
    function name(end) {
        const p = root[end]
        if (!p || !p.unnamed) return
        namer.run(lookup.args("here", "--", p.lat + "," + p.lng), there => {
            if (!there || !there.name) return               // its coordinates do
            const named = Object.assign({}, p, { name: there.name, unnamed: false })
            if (from === p) from = named
            else if (to === p) to = named                   // swapped meanwhile, too
        })
    }

    // Asked once the hand has rested: a way back and a change of mode after another are one request
    function ask(quietly) {
        still = quietly === true
        asker.drop()
        routes = []; index = 0; step = -1; trouble = ""
        if (open && from && to) wait.restart(); else wait.stop()
    }
    Timer {
        id: wait
        interval: 300
        onTriggered: asker.ask(root.lookup.args("route", "--mode=" + root.mode, "--", root.at(root.from), root.at(root.to)), (d, error) => {
            root.trouble = error
            if (!d) return
            root.routes = d.routes
            if (!root.still) root.found()
        })
    }
    function at(p) { return p.lat.toFixed(5) + "," + p.lng.toFixed(5) }

    // Over a restart (AppPlace): the ends and the mode; the way is read again, from the disk mostly. Not one from Current
    // location (now): it would be on the disk, and no longer true
    readonly property var kept: open && from && to && !from.now && !to.now ? { from: bare(from), to: bare(to) } : null
    function bare(p) { return { id: p.id || "", name: p.name, glyph: p.glyph, lat: p.lat, lng: p.lng } }
    function restore(k) {
        const whole = p => p && typeof p.name === "string" && typeof p.lat === "number" && typeof p.lng === "number"
        if (!k || !whole(k.from) || !whole(k.to)) return
        from = k.from; to = k.to; open = true
        ask(true)
    }
    Ask { id: asker; command: root.lookup.command }
    AppCli { id: namer; command: root.lookup.command }
}
