import QtQuick

// An open route's rows in the sidebar, one list to the keys: its places, its ways (with stops the one, and the others within a row of theirs), and under them a row a matter, each with its own
// under it when it is open: Charging (the stops proposed, then All chargers on the way, which opens within it), the traffic's
// disturbances, and Steps. One is open at a time (side). The keys only pass over the ways and these rows, and ⏎ picks or opens:
// going down to them would else always leave the last way picked (#6075). A row is { kind, i }.
QtObject {
    id: root
    required property QtObject hands    // RouteHands
    readonly property QtObject route: hands.route
    readonly property QtObject traffic: hands.traffic
    readonly property QtObject chargers: hands.chargers
    readonly property QtObject charge: hands.charge

    // What is open: "" (a new route's), "charging", "chargers" (within charging), "traffic" or "steps"
    property string side: ""
    readonly property var sides: ["charging", "chargers", "traffic", "steps"]
    // Not where no way was found: there is nothing to list, and the user's own layer shows. While one is being found it holds
    readonly property bool charging: side === "chargers" && route.charged && !route.trouble
    readonly property bool inCharging: side === "charging" || side === "chargers"
    function turn(which) {
        if (which === "ways") { route.picked.turn(); if (route.spot < 0) stand("fold", which); return }       // beside what is open under the way
        side = which === "charging" && inCharging ? "" : side !== which ? which : which === "chargers" ? "charging" : ""
        // What was looked at there is no row any more, nor a step's mark on the map; the keys stay on the row turned
        route.step = -1
        if (route.spot < 0) stand("fold", which)
    }
    // Charging opened for what was asked of it elsewhere: its stops shown on the map
    function toCharging() { if (inCharging) return; side = "charging"; route.step = -1 }
    // The charge at the start or the winter changed by its key: seen in Charging, unless another is open
    function charged() { if (side === "") toCharging() }
    // Chargers are only for an electric car's way: by bike and back they are closed
    readonly property Connections closing: Connections {
        target: root.route
        function onTripChanged() { root.side = ""; root.held = null }
        function onChargedChanged() { if (!root.route.charged && root.inCharging) root.side = "" }
        function onIndexChanged() { root.held = null }
        function onRoutesChanged() { if (root.held && ["way", "other"].includes(root.held.kind)) root.held = null }      // others now
    }
    function turnSteps() { if (!hands.open || !route.way || hands.services.on) return false; turn("steps"); return true }
    // The key: the route's chargers where it has them, else the layer of them all
    function turnChargers() { if (charging || hands.open && route.charged && !route.trouble) turn("chargers"); else chargers.everywhere = !chargers.everywhere }
    // The map's button, lit while any show: then it takes them all away
    function pressChargers() {
        if (!chargers.on) { turnChargers(); return }
        if (charging) turn("chargers")
        chargers.everywhere = false
    }

    readonly property var places: route.planned.concat(chargers.listed || [])       // the chargers among the rows, open or not
    readonly property var all: {
        const many = (kind, n) => Array.from({ length: n }, (_, i) => ({ kind: kind, i: i })), fold = id => [{ kind: "fold", i: id }]
        const top = many("place", route.places.length).concat(many("way", route.routes.length)), way = route.way, pick = route.picked
        if (!way) return top
        return top.concat(!pick.folded ? [] : fold("ways").concat(pick.shown ? many("other", pick.others.length) : []), !route.charged ? [] : fold("charging").concat(!inCharging ? [] : many("stop", route.planned.length).concat(fold("chargers"), charging ? many("charger", (chargers.listed || []).length) : [])),
            !traffic.rows.length ? [] : fold("traffic").concat(side === "traffic" ? many("jam", traffic.count) : []),
            fold("steps").concat(side === "steps" ? many("step", way.steps.length) : []))
    }
    function at(kind, i) { return all.findIndex(r => r.kind === kind && r.i === i) }
    readonly property int count: all.length

    // Where the keys are: on what is open or looked at when that is a row, else the row they came to last (held: a way or a fold,
    // which nothing else tells of), else the way picked
    property var held: null
    property int near: -1               // the one of `places` they went to: a charger may be among those along the route too
    readonly property int index: {
        if (route.spot >= 0) return route.spot
        let i = traffic.row >= 0 ? at("jam", traffic.row) : -1
        if (i < 0) { const n = places[near] && isOpen(places[near]) ? near : places.findIndex(isOpen), much = route.planned.length; if (n >= 0) i = n < much ? at("stop", n) : at("charger", n - much) }
        if (i < 0 && route.step >= 0) i = at("step", route.step)
        if (i < 0 && held) i = at(held.kind, held.i)
        return i < 0 && route.way ? at("way", route.index) : i
    }
    readonly property var row: all[index] || ({ kind: "", i: -1 })
    function isOpen(p) { return charge.at ? route.same(p, charge.at) : hands.win.isPlace(p) }

    // The keys come to a row: what it has on the map is shown
    function go(n) { const r = all[n]; if (r) show(r.kind, r.i) }
    function show(kind, i) {
        if (kind === "place") { goPlace(i); return }
        route.spot = -1
        if (hands.ideas) hands.ideas.drop()
        if (kind === "jam") { traffic.go(i); return }
        traffic.close()
        if (kind === "stop") { near = i; charge.show(route.planned[i], i); return }
        if (kind === "charger") { near = route.planned.length + i; hands.lookup.pick(chargers.bare(chargers.listed[i]), true); return }
        charge.close()
        if (places.some(hands.win.isPlace)) hands.lookup.close()        // its row would keep the keys
        if (kind !== "step") { route.step = -1; stand(kind, i); return }
        const s = route.way.steps[i], map = hands.map
        route.step = i
        map.goTo(map.beside({ lng: s.lng, lat: s.lat, zoom: Math.max(16, map.view.zoom) }), 900)
    }
    function stand(kind, i) { held = { kind: kind, i: i } }
    function goPlace(i) {
        const p = route.places[i]
        if (!p) return
        hands.closeTile()
        held = null
        route.spot = i
        hands.map.toSee(p)
    }
    // A way of them picked: a click, ⏎ or its number. The numbers go on to the others of a route with stops while they show, as do the map's lines
    function pick(i) {
        const n = i - route.routes.length
        if (n >= 0) { if (route.picked.shown) route.picked.take(n); return }
        show("way", i); held = null; route.show(i)
    }
    function click(kind, i) { if (kind === "way") pick(i); else if (kind === "other") route.picked.take(i); else show(kind, i) }
    // ⏎ on the row the keys are on: whether it did something there, or it is the way back to the map
    function enter() {
        if (row.kind === "place") { route.choosePlace(row.i); return true }
        if (row.kind === "fold") { turn(row.i); return true }
        if (row.kind === "way" && row.i !== route.index) { pick(row.i); return true }
        if (row.kind === "other") { route.picked.take(row.i); return true }
        return row.kind === "jam" && traffic.unfold()
    }
}
