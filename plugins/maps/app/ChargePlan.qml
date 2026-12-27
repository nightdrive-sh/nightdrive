import QtQuick
import Quickshell
import "Charge.js" as Charge

// Where to charge on a route the car's charge doesn't last (lib/chargeplan.py, #6035): asked for by itself while the picked way
// leaves less than the user wants, and only a proposal (ChargeProposal) until they add its stops, all or one by one (ChargeStops).
Item {
    id: root
    required property QtObject lookup
    required property QtObject route
    readonly property bool needed: route.charged && !route.picking && !!route.charge && !Charge.lasts(route.charge, Prefs.carLeastStop, Prefs.carLeastEnd)
    property var found: null            // { stops: [{ a charger as in Chargers.beside, place, old, arrive, leave, seconds, by }], seconds, charging, metres, end, guessed }
    property string trouble: ""
    readonly property var stops: found ? found.stops : []
    readonly property bool fresh: stops.some(s => !s.old)       // else only how much to charge changes

    // What the user has said of it, as chargeplan.py's wish; null: nothing. What they picked last, until there is a plan by it
    property var wish: null
    property var last: null             // { name, wish, held }: the pick's, and what was before it
    // The stops to show while a plan by a new wish is worked out: those it was asked with
    property var held: []
    readonly property var marked: found ? stops : trouble || !route.charged || route.picking || route.charge && !needed ? [] : held
    signal refused(string why)          // what was picked can't be done: the stops are as before it

    // One of them for another (a row of chargeswap.py's)
    function change(stop, row) {
        const now = stops.map(s => s === stop ? row : s)
        last = { name: row.name, wish: wish, held: stops }
        held = now
        around = places
        wish = row.wish
    }
    // Some of them have gone on the route: the rest stay what is proposed, as far as they do
    function keep(rest) {
        const left = rest.map(s => ({ lat: s.lat, lng: s.lng, at: s.by.at })), wants = wish && wish.want || []
        last = null
        held = rest
        around = places
        wish = !rest.length ? null : { want: wants.filter(w => left.some(p => route.same(w, p))), not: wish && wish.not || [], only: left, most: left.length }
    }
    // With another charge or car, or through other places than it was picked among, what was picked still is, but not that there
    // would be no others beside it: they were the best on that route alone
    readonly property string valued: JSON.stringify(Prefs.carValues)
    readonly property string places: JSON.stringify(given(route.places.filter(p => p)))
    property string around: ""          // the places the wish is of
    function loosen() { if (wish) wish = wish.want.length ? { want: wish.want, not: wish.not } : null }
    onValuedChanged: loosen()
    onPlacesChanged: if (places !== around) loosen()
    // An Undo's: the wish there was among those places
    function restore(was, of) { wish = was; around = of; if (places !== of) loosen() }
    Connections {
        target: root.route
        function onTripChanged() { root.wish = null; root.last = null; root.held = [] }
    }
    Connections { target: root.route.picked; function onTurned() { root.wish = null; root.last = null } }

    // Asked anew after a trouble (⌘R)
    function again() { if (trouble && asked) { trouble = ""; wait.restart() } }
    function given(places) { return places.map(p => ({ lat: p.lat, lng: p.lng, to: p.charge ? p.charge.to : undefined })) }
    // The settings go along: their file may not have the charge just changed yet
    readonly property string asked: needed ? JSON.stringify({ places: given(route.places), way: route.index, hold: route.picked.hold, values: Prefs.carValues, wish: wish || undefined }) : ""
    onAskedChanged: { found = null; trouble = ""; asker.drop(); if (asked) wait.restart(); else wait.stop() }
    Component.onCompleted: if (asked) wait.restart()
    // Once the hand has rested: the charge at the start is changed by fives, and each plan asks the public service for a way or more
    Timer {
        id: wait
        interval: 700
        onTriggered: asker.ask([root.asked], (d, error) => {
            const was = root.last
            if (d && d.dropped || was && (error || d.trouble)) {        // back to those before it, which the disk has
                root.last = null
                root.held = was ? was.held : []
                root.wish = was ? was.wish : null
                if (was) root.refused(error || d.trouble || was.name + " doesn't get you there. The stops are as before")
                return
            }
            root.trouble = error || d.trouble
            if (d && !d.trouble) { root.found = d; root.last = null; root.held = [] }
        })
    }
    Ask { id: asker; command: ["python3", Quickshell.shellDir + "/../lib/chargeplan.py"] }
}
