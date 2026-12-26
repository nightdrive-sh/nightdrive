import QtQuick
import qs
import qs.kit
import "Stops.js" as Stops

// What the window's keys, clicks and buttons do to an open route: its places given, moved and taken away, its ways and steps gone
// to. In the sidebar its rows are one list to the keys: the places (Route.places), then the ways, the traffic's disturbances on the one picked,
// the charging stops proposed, then the steps or chargers, whichever is open (side).
Item {
    id: root
    required property QtObject win
    required property QtObject route
    required property QtObject lookup
    required property QtObject services
    required property QtObject chargers
    required property QtObject charge   // ChargeStops
    required property QtObject here
    required property QtObject traffic
    required property Item map
    required property Item toast
    required property Item keys
    required property Item search

    // Stops suggested on the way: made with the first route
    readonly property QtObject ideas: suggester.item
    AppLater { id: suggester; under: root; file: Qt.resolvedUrl("SuggestStops.qml"); given: () => ({ hands: root }) }
    Connections { target: root.route; function onOpenChanged() { if (root.route.open) suggester.made() } }
    readonly property var suggestKeys: {
        const out = { ",": () => ideas && ideas.shift(-1) ? undefined : keys.pass, ".": () => ideas && ideas.shift(1) ? undefined : keys.pass }
        for (const k of ideas ? ideas.kinds : []) if (k.key) out[k.key] = () => { if (!ideas.ready) return keys.pass; ideas.press(k) }
        return out
    }
    // The tile open on the map, a charging stop's, a suggestion's or a disturbance's: closed, and whether there was one
    function closeTile() { if (traffic.close()) return true; if (ideas && ideas.close()) return true; const was = !!charge.at; charge.close(); return was }
    function change() { return !!ideas && ideas.change() || charge.change() }
    // A click on a charger that is the route's: proposed, suggested or accepted
    function opens(at) { if (ideas && ideas.pickAt(at)) return true; const its = charge.has(at); if (its) charge.show(at); return its }
    // The places taken with a charging stop, as the map marks the favourites, once they don't lie on the charger's mark; one clicked
    readonly property bool close: !!map.view && map.view.zoom >= 14.5
    readonly property var nears: route.open && !route.picking && close ? route.places.filter(p => p && p.near).map(p => ({ key: "near:" + p.near.id, name: p.near.name, glyph: Icons.g(p.near.glyph || "map-pin"), lng: p.near.lng, lat: p.near.lat })) : []
    function openNear(key) { const p = route.places.find(p => p && p.near && "near:" + p.near.id === key); if (p) lookup.pick(p.near, true) }

    // What is open under the ways in the sidebar: "" (a new route's), "steps" or "chargers", one at a time
    property string side: ""
    // Not where no way was found: there is nothing to list, and the user's own layer shows. While one is being found it holds
    readonly property bool charging: side === "chargers" && route.charged && !route.trouble
    function turn(which) {
        side = side === which ? "" : which
        route.step = -1                 // the one looked at is no row any more, nor a mark on the map
    }
    // Chargers are only for an electric car's way: by bike and back they are closed
    Connections {
        target: root.route
        function onTripChanged() { root.side = "" }
        function onChargedChanged() { if (!root.route.charged && root.side === "chargers") root.side = "" }
    }
    function turnSteps() { if (!open || !route.way || services.on) return false; turn("steps"); return true }
    // The key: the route's chargers where it has them, else the layer of them all
    function turnChargers() { if (charging || open && route.charged && !route.trouble) turn("chargers"); else chargers.everywhere = !chargers.everywhere }
    // The map's button, lit while any show: then it takes them all away
    function pressChargers() {
        if (!chargers.on) { turnChargers(); return }
        if (charging) turn("chargers")
        chargers.everywhere = false
    }

    readonly property int ways: route.places.length         // where the ways begin among the rows, and what comes under them
    readonly property int jams: ways + route.routes.length          // the traffic's disturbances, if any
    readonly property int planned: jams + traffic.count             // the chargers proposed
    readonly property int under: planned + route.planned.length
    property int near: -1               // the one of `places` the keys went to: a charger may be among those along the route too
    readonly property var places: route.planned.concat(chargers.listed || [])
    readonly property int count: under + (charging ? chargers.listed.length : side === "steps" && route.way ? route.way.steps.length : 0)
    readonly property int index: route.spot >= 0 ? route.spot : traffic.row >= 0 ? jams + traffic.row
        : places[near] && isOpen(places[near]) ? planned + near : places.some(isOpen) ? planned + places.findIndex(isOpen)
        : !route.way ? -1 : side !== "steps" || route.step < 0 ? ways + route.index : under + route.step
    function isOpen(p) { return charge.at ? route.same(p, charge.at) : win.isPlace(p) }
    function go(i) {
        if (i < ways) { goPlace(i); return }
        route.spot = -1
        if (ideas) ideas.drop()
        if (i >= jams && i < planned) { traffic.go(i - jams); return }
        traffic.close()
        near = i - planned
        if (near >= 0 && (near < places.length || charging)) { if (near < route.planned.length) charge.show(places[near], near); else if (places[near]) lookup.pick(chargers.bare(places[near]), true); return }
        charge.close()
        if (route.planned.some(win.isPlace)) lookup.close()         // its row would keep the keys
        if (i < jams) { route.show(i - ways); return }
        const n = i - under
        const s = route.way && route.way.steps[n]
        if (!s) return
        route.step = n
        map.goTo(map.beside({ lng: s.lng, lat: s.lat, zoom: Math.max(16, map.view.zoom) }), 900)
    }
    function goPlace(i) {
        const p = route.places[i]
        if (!p) return
        closeTile()
        route.spot = i
        map.toSee(p)
    }

    function start(p) { search.field.text = ""; lookup.close(); services.close(); route.begin(p) }
    // Home, from the place on the card, or one asked for
    function goHome() {
        const favourites = win.its.favourites, home = favourites.usual("home"), from = lookup.place
        if (!favourites.known) { favourites.then = goHome; return }      // pressed at once: not to where home was before
        if (!home) { win.askAddress("home"); return }
        search.field.text = ""
        lookup.close()
        services.close()
        route.begin(home, from)
    }
    // The place asked for: a favourite, a found place or a point of the map
    function give(p) {
        if (!p) return
        // My location: looked up first. Known only roughly it is no end, and the card says so
        if (p.here) { keys.toList(); here.find(spot => { if (route.picking) root.give(spot) }); return }
        const why = route.take(p)
        if (why) toast.show(why)
        else if (!route.picking) { search.field.text = ""; keys.toList() }
    }

    // The place on the card where it lengthens the way least, or without one, one asked for, last before the end
    readonly property bool open: route.open && !route.picking
    readonly property bool addable: open && !!lookup.place && route.fits(lookup.place)
    function add() {
        if (!open) return
        if (ideas && ideas.place) { ideas.accept(); return }
        if (charge.proposed) { charge.accept(); return }
        if (route.full) { toast.show("A route can have up to " + route.most + " stops"); return }
        if (!lookup.place) { route.chooseStop(); return }
        if (!addable) { toast.show("That place is already on the route"); return }
        const p = lookup.place, trip = route.trip, before = route.places
        search.field.text = ""
        const i = route.add(p)
        lookup.close()
        services.close()
        if (i >= 0) toast.show("Added as stop " + Stops.letter(i + 1), { action: "Undo", run: back(trip, before, () => dropNear(p, i + 1, before)) })
    }
    function goBack() {
        if (!open) return
        if (route.full) { toast.show("A route can have up to " + route.most + " stops"); return }
        if (!route.returnable) return
        const p = route.from, trip = route.trip, before = route.places
        route.goBack()
        toast.show("Returns to " + p.name, { action: "Undo", run: back(trip, before, () => dropNear(p, before.length, before)) })
    }
    // The route for the IPC's where()
    function told() {
        return { from: route.from && route.from.name, to: route.to && route.to.name, stops: route.stops.map(p => p.name), marks: Stops.marks(route.places).map(m => m.letter), spot: route.spot, picking: route.picking, mode: route.mode, side: side,
                 busy: route.busy, trouble: route.trouble, index: route.index, step: route.step, ways: route.routes.map(r => [r.metres, r.steps.length]), charge: route.charge,
                 plan: !route.plan || !route.plan.needed ? null : { trouble: route.plan.trouble, end: route.plan.found ? route.plan.found.end : null, wish: route.plan.wish, stops: route.planned.map(s => [s.name, s.arrive, s.leave]) },
                 tile: !charge.stop ? null : { name: charge.stop.name, kw: charge.stop.kw, state: charge.stop.state, arrive: charge.stop.arrive, leave: charge.stop.leave, place: charge.place, ready: charge.ready },
                 suggested: ideas ? ideas.told() : null, nears: route.places.filter(p => p && p.near).map(p => [p.name, p.near.name, p.near.metres]) }
    }
    // An Undo of what was just done to the places: as they were before it, or on a route changed meanwhile, `otherwise`
    function back(trip, before, otherwise) {
        const after = route.places
        return () => {
            if (!still(trip)) return
            if (after.length !== route.places.length || !after.every((o, n) => route.same(o, route.places[n]))) { otherwise(); return }
            route.order(before)
            before.forEach(route.name)         // an address that came meanwhile isn't in them
        }
    }
    // The place added away, where it is nearest to `at` among the route's. Not when it is there no more often than before it
    // was added: that one was given another in its place, and those left are the user's own
    function dropNear(p, at, before) {
        const its = route.places.map((o, n) => n).filter(n => route.same(route.places[n], p)).sort((a, b) => Math.abs(a - at) - Math.abs(b - at))
        if (its.length > before.filter(o => route.same(o, p)).length) route.drop(its[0])
    }
    // Whether it is the same route for an Undo. A place being picked is let go: its slot may not be there after it
    function still(trip) {
        if (route.trip !== trip || !route.from || !route.to) return false
        if (route.picking) { search.field.text = ""; route.cancel() }
        return true
    }
    // Another place on the card, by a click on the map: the keys' row is that one's, if it has one
    Connections { target: root.lookup; function onPlaceChanged() { if (root.lookup.place) root.route.spot = -1 } }
    function remove(i) {
        const p = route.places[i], trip = route.trip
        if (!open || !p) return
        const before = route.places, picked = route.spot
        if (!route.drop(i)) { toast.show(route.stops.length ? "Only " + route.from.name + " would be left on the route" : "A route needs a start and a destination"); return }
        if (picked >= 0) route.spot = Math.min(picked, route.places.length - 1)
        // On a route changed meanwhile, it goes where it fits best
        toast.show(p.name + " removed from the route", { action: "Undo", run: back(trip, before, () => route.add(p)) })
    }
    function move(d) {
        const i = route.spot, last = route.places.length - 1
        if (!open || i < 0) return false
        // Past a spot where a place would be beside itself, to the next one that will do
        let j = i + d
        while (j > 0 && j < last && !Stops.apart(Stops.moved(route.places, i, j))) j += d
        if (j >= 0 && j <= last) route.move(i, j)
        return true
    }
    Connections { target: root.route; function onRefused(why) { root.toast.show(why) } }
}
