import QtQuick
import qs.kit
import "MapMath.js" as M
import "Stops.js" as Stops

// The route's charging stops as the user takes them (#6060): the one whose tile is open on the map (ChargeTile, made with the first
// one), and the proposed ones (ChargePlan) put on the route, all or one alone. The route's places are changed through Route, its Undo is RouteHands'.
Item {
    id: root
    required property QtObject look
    required property QtObject route
    required property QtObject lookup
    required property QtObject chargers
    required property QtObject hands    // RouteHands
    required property Item map
    required property Item toast
    property bool hidden: false         // the search is over the map

    readonly property QtObject plan: route.plan
    property var at: null               // { lat, lng } of the open one, null for none
    property int row: -1                // which of the proposed ones it was opened as: by one there and back it is there twice
    readonly property var proposed: {
        const all = plan && at ? plan.marked : [], fits = s => !!s && route.same(s, at) && !(s.old && accepted(s) >= 0)
        return fits(all[row]) ? all[row] : all.find(fits) || null
    }
    readonly property int place: at && !proposed ? accepted(at) : -1       // among the route's places, once it is one
    // The open one: a charger as it is now, with { arrive, leave, seconds }, those null while the route is being found
    readonly property var stop: {
        if (proposed) return Object.assign({}, proposed, chargers.now(proposed), { kw: proposed.kw })
        const p = place >= 0 ? route.places[place] : null, c = p && route.charge
        if (!p) return null
        // While the charge doesn't last so far without a stop still only proposed, by the plan with that one
        const by = c && c.at[place] !== null ? { arrive: c.at[place], leave: p.charge.to, seconds: c.there && c.there[place] ? c.there[place].seconds : null }
            : plan && plan.stops.find(s => s.old && route.same(s, chargers.spot(p))) || { arrive: null, leave: p.charge.to, seconds: null }
        return Object.assign({ state: "" }, p, chargers.now(chargers.spot(p)), chargers.spot(p), { name: p.name, kw: p.charge.kw, arrive: by.arrive, leave: by.leave, seconds: by.seconds })
    }
    // Nothing is taken or changed while a plan or the route is being worked out
    readonly property bool ready: !!stop && !!route.way && (proposed ? !!plan.found : !plan.needed || !!plan.found)

    function accepted(p) { return route.charged && !route.picking ? route.places.findIndex(o => !!o && !!o.charge && route.same(chargers.spot(o), p)) : -1 }
    function has(p) { return !!plan && !route.picking && (plan.marked.some(s => route.same(s, p)) || accepted(p) >= 0) }
    function show(p, i) {
        lookup.close()
        row = i === undefined ? -1 : i
        at = { lat: p.lat, lng: p.lng }
        if (stop) tile.made().come(); else at = null
    }
    function close() { at = null }
    onStopChanged: if (at && !stop) at = null
    Connections { target: root.lookup; function onPlaceChanged() { if (root.lookup.place) root.at = null } }
    Connections { target: root.plan; function onRefused(why) { root.toast.show(why) } }
    Binding { target: root.chargers; property: "opened"; value: root.at }

    AppLater {
        id: tile
        under: root.map
        file: Qt.resolvedUrl("ChargeTile.qml")
        given: () => ({ c: root.look, stops: root, map: root.map })
    }

    // The stops of a plan (chargeplan.py's) on the route: `one` of them alone, or null for all. places: the route's it was made for
    // near: a place beside `one`, to go with it
    function put(d, one, places, near) {
        const rest = one ? d.stops.filter(s => !s.old && s !== one) : []
        const list = d.stops.filter(s => !rest.includes(s)).map(s => ({ at: s.place - rest.filter(o => o.place < s.place).length, old: s.old, place: chargers.bare(s), charge: { to: s.leave, kw: s.kw, lat: s.lat, lng: s.lng }, near: s === one ? near : undefined }))
        lookup.close()
        route.chargeAt(list, places)
        plan.keep(rest)
    }
    // An Undo of that: what had been picked is proposed again too
    function undo(otherwise) {
        const wish = plan.wish, places = plan.places, before = route.places, trip = route.trip
        return () => { const run = hands.back(trip, before, () => otherwise(before)); return { action: "Undo", run: () => { run(); if (plan) plan.restore(wish, places) } } }
    }
    // A place taken with a stop: by its name, or where both have the same one (ABC), by what it is
    function words(near, s) { return near.name === s.name ? "its " + (near.what || "other place") : near.name }
    function accept() { if (proposed && ready) take(proposed) }
    function take(s, near) {
        const back = undo(before => s.old ? null : hands.dropNear(s, s.place, before))
        put(plan.found, s, undefined, near)
        close()
        toast.show(s.name + " added" + (near ? ", with " + words(near, s) : ""), back())
    }
    function addAll() {
        if (!hands.open || !plan || !plan.found) return     // with no stops, those there were to charge at aren't needed
        const fresh = plan.stops.filter(s => !s.old), back = undo(before => fresh.slice().reverse().forEach(s => hands.dropNear(s, s.place, before)))
        close()
        put(plan.found, null)
        toast.show(!fresh.length ? "Charging updated" : fresh.length === 1 ? "Charging stop added" : fresh.length + " charging stops added", back())
    }
    function remove() { const i = place; close(); hands.remove(i) }
    // The keys' Change: whether there is one to change
    function change() { if (!at) return false; tile.made().change(); return true }
    // Another in the open one's place, a row of chargeswap.py's: proposed, or on the route by the plan made with it
    function propose(r) { plan.change(proposed, r); row = -1; at = { lat: r.lat, lng: r.lng }; tile.made().come() }
    function replace(d, r, places) {
        const was = route.places[place], one = d.stops.find(s => !s.old && route.same(s, r))
        const back = undo(before => { hands.dropNear(r, one.place, before); route.add(was) })
        put(d, one, places)
        at = { lat: r.lat, lng: r.lng }
        toast.show(was.name + " changed to " + r.name, back())
    }
}
