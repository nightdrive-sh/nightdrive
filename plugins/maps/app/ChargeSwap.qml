import QtQuick
import Quickshell
import qs
import qs.kit
import "Charge.js" as Charge

// Another charger for a route's charging stop (#6060): the tile's Change. A menu of those with which the trip takes the least time, by
// lib/chargeswap.py from what is known here; only the one picked is asked of the route service. In a proposed one's place it is
// proposed, in an accepted one's it goes on the route.
Item {
    id: root
    required property QtObject c
    required property QtObject stops    // ChargeStops
    required property Item map
    property bool busy: finder.busy || maker.busy
    readonly property QtObject route: stops.route

    // The route without the open stop, if it is there already
    function without() { return route.places.filter((p, i) => i !== stops.place) }
    function open(anchor) {
        if (!stops.ready || busy) return
        const s = stops.stop, own = stops.place >= 0, plan = route.plan
        const asked = { places: plan.given(own ? without() : route.places), way: own ? 0 : route.index, hold: route.picked.hold, values: Prefs.carValues, wish: plan.wish || undefined,
                        current: own ? { lat: s.lat, lng: s.lng, leg: stops.place - 1 } : { lat: s.lat, lng: s.lng, at: s.by.at },
                        stops: plan.stops.filter(o => !o.old).map(o => ({ lat: o.lat, lng: o.lng, by: o.by })),
                        seconds: plan.found ? plan.found.seconds : route.way.seconds + (route.charge.charging || 0) }
        menu.title = "Instead of " + s.name
        menu.open(anchor, [{ text: "Finding other chargers…", busy: true, stay: true }], -1)
        finder.ask([JSON.stringify(asked)], (d, error) => {
            if (!menu.shown) return
            const rows = d ? d.others : []
            menu.turn(rows.length ? rows.map(line) : [{ text: error || "No other chargers here get you there", glyph: "info", stay: true }], 0)
        })
    }
    function line(r) {
        return { text: r.name, note: r.kw + " kW · " + Charge.free(r), detail: Charge.more(r.more), glyph: "ev-charger", tint: Charge.tint(r.state, c), row: r }
    }
    function pick(r) {
        if (stops.proposed) { stops.propose(r); return }
        if (stops.place < 0) return
        // On the route already: not before it is known to get there
        const before = route.places
        maker.ask([JSON.stringify({ places: route.plan.given(without()), way: 0, hold: route.picked.hold, values: Prefs.carValues, wish: r.wish })], (d, error) => {
            const same = route.places.length === before.length && route.places.every((p, i) => p && before[i] && route.same(p, before[i]))
            if (!same || stops.place < 0) stops.toast.show("The route changed meanwhile. Choose the charger again")
            else if (error || d.trouble || d.dropped) stops.toast.show(error || d.trouble || r.name + " doesn't get you there. The stop is as before")
            else stops.replace(d, r, without())      // as they are now: one may have got its address
        })
    }
    AppMenu {
        id: menu
        c: root.c
        search: false; offsetX: 0
        menuWidth: Math.min(340, root.map.width - 24)
        onPicked: item => { if (item.row) root.pick(item.row) }
        onClosed: finder.drop()
    }
    // Picked for the stop that was open then
    Connections { target: root.stops; function onAtChanged() { maker.drop(); menu.close() } }
    Ask { id: finder; command: ["python3", Quickshell.shellDir + "/../lib/chargeswap.py"] }
    Ask { id: maker; command: ["python3", Quickshell.shellDir + "/../lib/chargeplan.py"] }
}
