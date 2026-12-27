import QtQuick
import qs.kit
import "Charge.js" as Charge
import "Stops.js" as Stops

// The way from one place to another (lib/valhalla.py): its ends, the stops between them, how it is gone and what was found.
// Each is a place of Lookup's or a favourite. While one is picked (picking), the search, a favourite and a click on the map give
// it (take) instead of showing the place. Open with nothing to pick, it always has both ends. Its places are one list to what
// orders them (places: the start, the stops, the end). A place may be in it again, there and back, but not twice in a row.
Item {
    id: root
    required property QtObject lookup
    property bool open: false
    property string picking: ""         // "from", "to", "stop", or "": all are known
    property int slot: 0                // the stop being picked: its place among stops, their count for a new one
    property var from: null
    property var to: null
    property var stops: []
    readonly property var places: [from].concat(stops, [to])
    readonly property int most: 8       // lib/valhalla.py's STOPS
    readonly property bool full: stops.length >= most
    property int spot: -1               // the one of places the sidebar's keys are on, -1: none
    property int trip: 0                // which route this is, for an Undo that comes after it is closed
    property string mode: "car"
    readonly property var modes: Prefs.modes

    property var routes: []             // [{ seconds, metres, via, toll, ferry, line, box, steps }], Valhalla's best first
    property int index: 0               // the one picked, and how it is kept to (RoutePick)
    readonly property QtObject picked: picker
    property int step: -1               // the step of it looked at, -1: the whole way
    property string trouble: ""
    readonly property bool busy: wait.running || asker.busy
    readonly property var way: routes[index] || null
    // The charge left in the user's electric car at each of places, by way: Charge.arrive's, [] without a car
    readonly property bool charged: open && mode === "car" && Prefs.car !== null
    readonly property var charges: charged ? routes.map(r => Charge.arrive(r, Prefs.car, Prefs.carStart, Prefs.winter ? Prefs.carWinter : 0, charging)) : []
    // The stops to charge at, by place: null or { to: the charge it is left with, kw: the charger's }, as ChargePlan proposed them
    readonly property var charging: places.map(p => p && p.charge || null)
    readonly property var plan: planner.item                             // null without an electric car
    readonly property var planned: plan ? plan.stops : []                // the stops it proposes
    readonly property var charge: charges[index] || null
    readonly property int outStep: charge && way ? Charge.outStep(way, charge.out) : -1      // where it runs out
    property bool still: false          // found again after a restart: the map stays where it was

    signal found()                      // the way there, to be shown whole
    signal pick()                       // an end is to be picked
    signal refused(string why)          // what was asked can't be done to the places
    signal begun()                      // to a place of its own: no longer the saved route it was (RouteKeep)

    // To a place, or with none, to one picked first; from `start`, or the end there was, if any
    function begin(p, start) {
        if (!open) {
            from = null; to = null; stops = []
            if (Prefs.mode) mode = Prefs.mode       // the settings' own; without one, the mode used last
        }
        open = true
        if (start) { from = start; stops = []; trip++ }     // a route of its own
        if (p) { to = whole(p); name(to); begun() }
        const left = Stops.joined(places)               // the new end was the stop before it, or the start alone
        if (left.length > 1) stops = left.slice(1, -1); else { from = null; stops = [] }
        ask()
        next()
    }
    function choose(end) { open = true; picking = end; pick() }
    // One of places to be picked anew
    function choosePlace(i) {
        if (i <= 0 || i > stops.length) { choose(i <= 0 ? "from" : "to"); return }
        slot = i - 1
        choose("stop")
    }
    function chooseStop() { slot = stops.length; choose("stop") }
    // Why a place can't be the one being picked, or "": beside itself it leads nowhere
    function unfit(p) {
        const list = places.slice(), i = picking === "from" ? 0 : picking === "to" ? list.length - 1 : slot + 1
        list.splice(i, picking === "stop" && slot >= stops.length ? 0 : 1, p)       // a new stop, or one in another's place
        return Stops.apart(list) ? "" : stops.length || picking === "stop" ? twice : "Start and destination can't be the same"
    }
    readonly property string twice: "The same place can't be twice in a row"
    // The place being picked. "" when it is taken, else why it isn't
    function take(p) {
        const end = picking, why = end ? unfit(p) : "No route is open"
        if (why) return why
        if (end === "stop") stops = stops.slice(0, slot).concat([p], stops.slice(slot + 1)); else root[end] = p
        name(p)
        ask()
        next()
        return ""
    }
    // Whether a stop there would be somewhere other than beside itself
    function fits(p) { return !!from && !!to && Stops.best(places, p, null) >= 0 }
    // A stop where it lengthens the way least, or at `at` among the stops; its place there, -1 when it isn't put
    function add(p, at) {
        if (!open || !from || !to || full) return -1
        p = whole(p)
        const i = at === undefined ? Stops.best(places, p, way) : Math.max(0, Math.min(stops.length, at))
        const list = i < 0 ? stops : stops.slice(0, i).concat([p], stops.slice(i))
        if (i < 0 || !Stops.apart([from].concat(list, [to]))) return -1
        stops = list
        name(p)
        ask()
        return i
    }
    // There and back: the start is the end too, and what was the end the last stop
    readonly property bool returnable: !!from && !!to && !full && !same(from, to)
    function goBack() { if (open && returnable) order(places.concat([from])) }
    // One of places away, or to another place among them. The first is always the start and the last the end. Whether it went:
    // of the same place on both sides of it only one is left, and a route is of two at least
    function drop(i) {
        const left = Stops.joined(places.filter((p, n) => n !== i))
        if (!places[i] || left.length < 2) return false
        order(left)
        return true
    }
    // The stops ChargePlan proposed, each a place with its charge and `at`, where among places it goes (old: it is there already), and `of` is places without
    // the one another takes the place of
    // planned: it is there for the charging, and goes with the way it was proposed for (RoutePick.take)
    // `near` of one: a place beside it, taken with it (SuggestStops)
    function chargeAt(list, of) {
        const all = (of || places).map(p => p.charge ? Object.assign({}, p, { charge: undefined }) : p)
        for (const s of list) all.splice(s.at, s.old ? 1 : 0, Object.assign({}, s.old ? all[s.at] : Object.assign({ planned: true }, s.place), { charge: s.charge }, s.near ? { near: s.near } : {}))
        order(all, true)        // the way is much the same: the map stays, for the next one to be looked at
    }
    function move(i, j) {
        if (i === j || !from || !to || !places[i] || !places[j]) return
        const list = Stops.moved(places, i, j)
        if (!Stops.apart(list)) { refused(twice); return }
        order(list)
        spot = j
    }
    function order(list, quietly) {
        from = list[0]; to = list[list.length - 1]; stops = list.slice(1, -1)
        ask(quietly)
    }
    function next() {
        picking = !to ? "to" : !from ? "from" : ""
        if (picking) pick()
    }
    // Leaves the picking: the ends stay as they were, and without both there is no way to show
    function cancel() { if (from && to) picking = ""; else close() }
    function close() { open = false; picking = ""; from = null; to = null; stops = []; trip++; ask() }
    function swap() {
        if (!from || !to) return
        // The one being picked is the same one after it; a new stop goes last either way
        if (picking === "stop" && slot < stops.length) slot = stops.length - 1 - slot
        else if (picking === "from" || picking === "to") picking = picking === "from" ? "to" : "from"
        order(places.slice().reverse())
    }
    function go(how) { if (how === mode || !modes.includes(how)) return; mode = how; ask() }
    function turnMode() { go(modes[(modes.indexOf(mode) + 1) % modes.length]) }
    function show(i) { if (routes[i]) { picker.choose(i); index = i; step = -1; spot = -1; found() } }
    function same(a, b) { return Stops.same(a, b) }

    // What a click on the map gives (MapView's asked), as a place: its address comes after (name)
    function pointAt(at) {
        return { id: at.id || "", name: at.name || at.lat.toFixed(5) + ", " + at.lng.toFixed(5), unnamed: !at.name, glyph: "map-pin", kind: "",
                 brief: "", address: [], lat: at.lat, lng: at.lng, zoom: 16 }
    }
    // A point just clicked, whose card hadn't its address yet: it is asked for here
    function whole(p) { return !p.id && !p.kind && /^-?\d+\.\d{5}, -?\d+\.\d{5}$/.test(p.name) ? pointAt({ lat: p.lat, lng: p.lng }) : p }
    function name(p) {
        if (!p || !p.unnamed) return
        namer.run(lookup.args("here", "--", p.lat + "," + p.lng), there => {
            if (!there || !there.name) return               // its coordinates do
            const named = Object.assign({}, p, { name: there.name, unnamed: false })
            if (from === p) from = named                    // wherever it is by now, more than once maybe
            if (to === p) to = named
            if (stops.includes(p)) stops = stops.map(s => s === p ? named : s)
        })
    }

    // Asked once the hand has rested: a way back and a change of mode after another are one request
    function ask(quietly) {
        still = quietly === true
        asker.drop()
        routes = []; index = 0; step = -1; spot = -1; trouble = ""
        if (open && from && to) wait.restart(); else wait.stop()
    }
    Timer {
        id: wait
        interval: 300
        onTriggered: asker.ask(root.lookup.args("route", "--no-plan", "--mode=" + root.mode, ...root.via, "--", root.at(root.from), root.at(root.to)), (d, error) => {
            root.trouble = error
            if (!d) return
            root.index = picker.found(d)        // before the ways: nobody sees another one picked meanwhile
            root.routes = d.routes
            if (!root.still) root.found()
        })
    }
    // What a command that finds the way again is told beside its ends
    readonly property var via: picker.args.concat(stops.map(s => "--via=" + at(s)))
    function at(p) { return p.lat.toFixed(5) + "," + p.lng.toFixed(5) }

    // Over a restart (AppPlace): the places and the mode; the way is read again, from the disk mostly. Not one from Current
    // location (now): it would be on the disk, and no longer true
    readonly property var kept: open && from && to && !places.some(p => p.now) ? { from: bare(from), to: bare(to), stops: stops.map(bare), pick: picker.kept } : null
    function bare(p) { return { id: p.id || "", name: p.name, glyph: p.glyph, kind: p.kind || "", lat: p.lat, lng: p.lng, charge: p.charge, near: p.near, planned: p.planned } }
    function restore(k) {
        const whole = p => p && typeof p.name === "string" && typeof p.lat === "number" && typeof p.lng === "number"
        if (!k || !whole(k.from) || !whole(k.to)) return
        const sound = v => v && v.to >= 0 && v.to <= 100 && v.kw > 0
        const bare = p => Object.assign({}, p, { charge: sound(p.charge) ? p.charge : undefined, near: whole(p.near) && p.near.metres >= 0 ? p.near : undefined, planned: p.planned === true || undefined })
        from = bare(k.from); to = bare(k.to); stops = Array.isArray(k.stops) ? k.stops.filter(whole).slice(0, most).map(bare) : []; open = true
        picker.restore(k.pick)
        ask(true)
    }
    // A saved one (lib/routestore.py), in the stead of what was open: shown whole
    function reopen(d) {
        close()
        if (modes.includes(d.mode)) mode = d.mode
        restore({ from: d.places[0], to: d.places[d.places.length - 1], stops: d.places.slice(1, -1), pick: d.pick })
        still = false
    }
    Ask { id: asker; command: root.lookup.command }
    RoutePick { id: picker; route: root }
    Loader { id: planner; active: root.charged; sourceComponent: ChargePlan { lookup: root.lookup; route: root } }
    AppCli { id: namer; command: root.lookup.command }
}
