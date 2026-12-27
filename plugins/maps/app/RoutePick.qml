import QtQuick
import "Stops.js" as Stops

// Which of the ways found the user picked, and the ones they didn't (#6082). The pick holds through what is put on the route after
// it: every request takes the way's hold along (args; lib/holdway.py). It is of two ends and a way of travel, and in force while
// the route has them (held): with another start or destination, turned round or by bike it isn't, and is again once an Undo or a change
// back brings them. Going on from the destination, or back from it, leaves it be.
Item {
    id: root
    required property QtObject route
    property var way: null              // { from, to, mode, hold } picked, null for none: the service's best is taken
    readonly property var held: fits(way) ? way : null
    readonly property var hold: held ? held.hold : undefined
    readonly property var args: held ? ["--hold=" + JSON.stringify(held.hold)] : []
    signal turned()                     // to another way
    signal lost()                       // the service has it no more, or no road by it to a stop: its best is there instead
    signal swapped(var before, var was, bool charges)      // another taken with stops on the route: the places and the pick there were, and whether charging stops went

    function fits(w) {
        const list = route.places
        return !!w && w.mode === route.mode && !!list[0] && Stops.same(w.from, list[0]) && list.slice(1).some(p => !!p && Stops.same(w.to, p))
    }

    // The ways between two places alone, as they were last found: { from, to, mode, routes, held: which was picked by the answer }
    property var base: null
    // Where the ways are to: on a route that comes back to its start, the last place of the user's own before it
    readonly property var goal: held ? held.to : !route.from || !route.to ? null : !Stops.same(route.from, route.to) ? route.to : route.stops.filter(p => !p.planned).pop() || null
    readonly property var known: base && goal && route.from && base.mode === route.mode && Stops.same(base.from, route.from) && Stops.same(base.to, goal) ? base.routes : null
    readonly property int taken: {
        if (!known || !held) return 0
        const own = JSON.stringify(held.hold), i = known.findIndex(r => JSON.stringify(r.hold) === own)
        return i >= 0 ? i : typeof base.held === "number" ? base.held : 0
    }
    // With stops on the route there is one way through them, and the others are folded under it. Until they are known there may be some
    readonly property bool folded: route.stops.length > 0 && !route.picking && !!route.way && !!goal && (!known || known.length > 1)
    property bool open: false
    readonly property bool shown: folded && open
    property string trouble: ""
    // [{ way, more: seconds beside the one picked, both without the stops }]
    readonly property var others: folded && known ? known.map(w => ({ way: w, more: w.seconds - known[taken].seconds })).filter((o, i) => i !== taken) : []

    function turn() { open = !open }
    // Not known in a window opened again, nor once the ends or the way of travel are others while it is open: the disk has them mostly
    readonly property string wanted: shown && !known ? JSON.stringify([route.at(route.from), route.at(goal), route.mode]) : ""
    onWantedChanged: { asker.drop(); trouble = ""; if (wanted) read() }
    function read() {
        const ends = { from: route.from, to: goal, mode: route.mode }
        asker.ask(route.lookup.args("route", "--no-plan", "--mode=" + ends.mode, ...args, "--", route.at(ends.from), route.at(ends.to)), (d, error) => {
            trouble = error
            if (d) base = Object.assign(ends, { routes: d.routes, held: d.held })
        })
    }

    // The route's own answer: which of its ways is the one picked. One the service has no more is let go of
    function found(d) {
        if (route.stops.length) { if (held && d.routes[0].free) letGo(); return 0 }
        base = { from: route.from, to: route.to, mode: route.mode, routes: d.routes, held: d.held }
        if (!held) return 0
        if (typeof d.held === "number") return d.held       // null: none of them
        letGo()
        return 0
    }
    function letGo() { way = null; turned(); lost() }
    // One of the ways between two places alone
    function choose(i) {
        const other = i !== route.index, r = route.routes[i]
        if (route.stops.length || !r.hold) return
        way = { from: route.from, to: route.to, mode: route.mode, hold: r.hold }
        if (other) turned()
    }
    // One of the others in its place: the stops stay, but those to charge at were for the way that is left. Of one with a
    // place of the user's beside it (near), that place is what stays
    function take(i) {
        const o = others[i]
        if (!o || !o.way.hold) return
        const before = route.places, was = way, stops = route.stops.map(p => !p.planned || Stops.same(p, goal) ? p : p.near ? Object.assign({}, p.near, { what: undefined, metres: undefined }) : null).filter(p => p)
        way = { from: route.from, to: goal, mode: route.mode, hold: o.way.hold }
        open = false
        turned()
        route.order(Stops.joined([route.from].concat(stops, [route.to]).map(p => p.charge ? Object.assign({}, p, { charge: undefined }) : p)))
        swapped(before, was, before.some(p => p.charge))
    }
    // An Undo of that
    function back(was) { way = was; turned() }

    // Over a restart, with the route
    readonly property var kept: held ? { from: end(held.from), to: end(held.to), mode: held.mode, hold: held.hold } : undefined
    function end(p) { return { lat: p.lat, lng: p.lng } }
    function restore(k) {
        const whole = p => p && typeof p.lat === "number" && typeof p.lng === "number"
        if (k && whole(k.from) && whole(k.to) && Array.isArray(k.hold) && k.hold.length > 1 && k.hold.every(p => Array.isArray(p) && p.length === 3)) way = k
    }
    Connections { target: root.route; function onTripChanged() { root.way = null; root.base = null; root.open = false } }
    Ask { id: asker; command: root.route.lookup.command }
    readonly property bool busy: asker.busy
}
