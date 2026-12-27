import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Stops.js" as Stops

// A stop suggested on the open route (#6062): a press of Charge, Food or Cafe (lib/suggest.json) in AddStop's menu asks lib/suggest.py for one good
// place and a few others, and it opens on the map as a charging stop does (SuggestTile). Nothing goes on the route before Accept. A place beside
// a charger the car stops at anyway is no stop of its own: it goes along with that one (`near`). When the car's charge doesn't last,
// Charge is what ChargePlan proposes. Made with the first route (RouteHands).
Item {
    id: root
    required property QtObject hands    // RouteHands
    readonly property QtObject route: hands.route
    readonly property QtObject charge: hands.charge
    readonly property QtObject plan: route.plan

    readonly property var all: JSON.parse(file.text())
    readonly property var kinds: all.filter(k => !k.modes || k.modes.includes(route.mode))
    property var kind: null             // the one asked for last, while it is of use
    property var found: null            // { place, others }: rows of suggest.py's
    readonly property var place: found ? found.place : null
    readonly property var others: found ? found.others : []
    property string trouble: ""         // why there is none, under Add stop
    property bool waits: false          // for the charging stops, which it goes by
    property int turn: 0                // asked earlier (-1) or later (1) than the open one
    readonly property bool busy: finder.busy || waits
    readonly property bool ready: hands.open && !!route.way

    // The route it is asked for: another one has no use of it
    readonly property string around: hands.open && route.from && route.to ? JSON.stringify([route.places.map(route.at), route.mode, route.index, route.picked.hold]) : ""
    onAroundChanged: { drop(); trouble = "" }
    // What the charging goes by: with another charge at the start or another plan, what was found by it or is being asked isn't so
    readonly property string charged: plan ? plan.asked + plan.valued : ""
    onChargedChanged: {
        if (place && (place.charge || place.had !== undefined || place.arrive !== place.at || plan && plan.needed)) drop()
        else if (finder.busy) { finder.drop(); turn = 0; if (!place) go() }
    }
    function drop() { finder.drop(); weigher.drop(); found = null; kind = null; waits = false; turn = 0 }
    // Whether there was something to close
    function close() { const was = place !== null || busy; drop(); return was }

    function press(k) {
        if (!ready) return
        const again = !!kind && kind.id === k.id && (place !== null || busy)
        drop()
        trouble = ""
        if (again) return
        kind = k
        hands.lookup.close(); hands.services.close()
        if (k.id !== "charge") charge.close()
        go()
    }
    function go() {
        waits = !!plan && plan.needed && !plan.found && !plan.trouble
        if (waits) return
        if (kind.id === "charge" && plan && plan.needed) {
            const fresh = plan.stops.map((s, i) => i).filter(i => !plan.stops[i].old), now = plan.stops.indexOf(charge.proposed)
            if (plan.trouble) { trouble = plan.trouble; kind = null; return }
            // Pressed again, the next one
            if (fresh.length) { const i = fresh[(fresh.indexOf(now) + 1) % fresh.length]; kind = null; hands.rows.toCharging(); charge.show(plan.stops[i], i); return }
        }
        charge.close()
        ask({})
    }
    Connections {
        target: root.plan
        function onFoundChanged() { if (root.waits) root.go() }
        function onTroubleChanged() { if (root.waits) root.go() }
        // The charge lasts after all; or it doesn't any more, and one comes later than was told
        function onNeededChanged() { if (root.waits) root.go(); else if (root.place) root.drop() }
    }
    onPlanChanged: if (waits) go()

    // Where among the route's places a stop of the plan is that is on it already
    function placeOf(s) { return s.place - plan.stops.filter(o => !o.old && o.place < s.place).length }
    // The stops to charge at, as suggest.py's Trip takes them: the plan's, or those on the route
    function charges() {
        if (!plan || !route.charge) return []
        if (plan.found) return plan.stops.map(s => ({ lat: s.lat, lng: s.lng, name: s.name, at: s.by.at, metres: s.metres, seconds: s.seconds, place: s.old ? placeOf(s) : null, to: s.leave, kw: s.kw }))
        const there = route.charge.there || [], out = []
        let at = 0, metres = 0
        route.places.forEach((p, i) => {
            if (i) { at += route.way.parts[i - 1].seconds; metres += route.way.parts[i - 1].metres }
            if (p.charge && there[i]) out.push(Object.assign({ name: p.name, at: at, metres: metres, seconds: there[i].seconds, place: i, to: p.charge.to, kw: p.charge.kw }, hands.chargers.spot(p)))
        })
        return out
    }
    function asked(more) {
        return [JSON.stringify(Object.assign({ kind: kind.id, places: route.places.map(p => ({ lat: p.lat, lng: p.lng })), way: route.index, hold: route.picked.hold, mode: route.mode, charges: charges(), lang: hands.lookup.lang,
                                               values: route.charged ? Prefs.carValues : undefined, connector: Prefs.car ? "" : Prefs.plug }, more))]
    }
    function ask(more) {
        weigher.drop()
        finder.ask(asked(more), (d, error) => {
            const why = error || (d.place ? "" : d.trouble), was = turn
            turn = 0
            if (why && was) { hands.toast.show(why); return }       // the open one stays
            trouble = why || d.trouble
            if (why) { found = null; kind = null; return }
            found = d
            tile.made().come()
        })
    }
    // Earlier (-1) or later (1) on the way than the open one
    function shift(d) {
        if (!place || busy) return false
        const step = Math.max(600, Math.min(2700, route.way.seconds * 0.12)), gap = Math.max(300, route.way.seconds * 0.03)
        turn = d
        ask(d < 0 ? { at: Math.max(0, place.at - step), before: place.at - gap } : { at: place.at + step, after: place.at + gap })
        return true
    }
    // One of the others in the open one's place. It was told as thought: what it really adds is asked now
    function pick(row) {
        if (!place || !row || row === place) return
        finder.drop()
        turn = 0
        found = { place: row, others: [place].concat(others.filter(o => o !== row)) }
        tile.made().come()
        if (row.rough) weigher.ask(asked({ want: row }), (d, error) => {
            if (place !== row) return
            if (d && d.place) found = { place: d.place, others: others }
            else if (!error) { hands.toast.show("No road leads to " + row.name); drop() }
        })
    }
    function pickAt(at) { const row = [place].concat(others).find(p => p && route.same(p, at)); if (row) pick(row); return !!row }
    function pickId(id) { const row = [place].concat(others).find(p => p && p.id === id); if (row) pick(row); return !!row }
    function change() { if (!place) return false; tile.made().change(); return true }

    function bare(p) { const q = {}; for (const k of ["id", "name", "kind", "glyph", "lat", "lng", "address", "full", "brief", "cc", "zoom", "box"]) q[k] = p[k]; return q }
    function accept() {
        const p = place
        if (!p || !ready) return
        if (p.charge) { along(p); return }
        if (route.full) { hands.toast.show("A route can have up to " + route.most + " stops"); return }
        const stop = bare(p), trip = route.trip, before = route.places, i = p.leg + 1
        if (p.had !== undefined) stop.planned = true, stop.charge = { to: p.to, kw: p.kw, lat: p.lat, lng: p.lng }
        drop()
        route.order(before.slice(0, i).concat([stop], before.slice(i)), true)      // the map stays: the way is much the same
        hands.toast.show(p.name + " added as stop " + Stops.letter(i), { action: "Undo", run: hands.back(trip, before, () => hands.dropNear(stop, i, before)) })
    }
    // With the charging stop it is beside: proposed yet, that is what goes on the route
    function along(p) {
        const near = Object.assign(bare(p), { glyph: kind.glyph, what: kind.one, metres: p.charge.metres }), at = p.charge
        const s = plan && plan.found ? plan.stops.find(s => route.same(s, at) && (s.old ? placeOf(s) === at.place : at.place === null && s.by.at === p.at)) : null
        drop()
        if (s) { charge.take(s, near); return }
        const trip = route.trip, before = route.places
        if (!before[at.place]) { hands.toast.show("The charging stops changed meanwhile. Try again"); return }
        route.order(before.map((q, i) => i === at.place ? Object.assign({}, q, { near: near }) : q), true)
        hands.toast.show(before[at.place].name + " now has " + charge.words(near, before[at.place]), { action: "Undo", run: hands.back(trip, before, () => forget(near)) })
    }
    function forget(near) { route.order(route.places.map(q => q.near && route.same(q.near, near) ? Object.assign({}, q, { near: undefined }) : q), true) }

    // On the map: those that aren't chargers as the services are, the open one with a ring
    readonly property bool power: !!kind && kind.id === "charge"
    function markOf(p) { return [p.lng, p.lat, p.open === true ? "open" : "unknown", p.name, p.id] }
    readonly property var marks: place && !power ? { glyph: Icons.g(kind.glyph), marks: [place].concat(others).map(markOf) } : null
    readonly property var mark: place && !power ? markOf(place) : null
    Binding { target: root.hands.chargers; property: "suggested"; value: root.place && root.power ? [root.place].concat(root.others) : [] }
    // Another thing opened: its card or tile, or services searched for
    Connections { target: root.hands.lookup; function onPlaceChanged() { if (root.hands.lookup.place) root.drop() } }
    Connections { target: root.charge; function onAtChanged() { if (root.charge.at) root.drop() } }
    Connections { target: root.hands.services; function onOnChanged() { if (root.hands.services.on) root.drop() } }

    // For the IPC's where()
    function told() {
        const one = p => ({ name: p.name, at: p.at, metres: p.metres, more: p.more, rough: p.rough, open: p.open, charge: p.charge && p.charge.name, leg: p.leg })
        return { kind: kind ? kind.id : "", busy: busy, trouble: trouble, place: place ? one(place) : null, others: others.map(one) }
    }
    AppLater {
        id: tile
        under: root.hands.map
        file: Qt.resolvedUrl("SuggestTile.qml")
        given: () => ({ c: root.hands.win.look, ideas: root, map: root.hands.map })
    }
    FileView { id: file; path: Quickshell.shellDir + "/../lib/suggest.json"; blockLoading: true }
    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/suggest.py"]
    Ask { id: finder; command: root.command }
    Ask { id: weigher; command: root.command }
}
