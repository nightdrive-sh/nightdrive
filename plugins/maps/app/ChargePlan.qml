import QtQuick
import Quickshell
import "Charge.js" as Charge

// Where to charge on a route the car's charge doesn't last (lib/chargeplan.py, #6035): asked for by itself while the picked way
// leaves less than the user wants, and only a proposal (ChargeProposal) until they add its stops (RouteHands.addPlanned).
Item {
    id: root
    required property QtObject lookup
    required property QtObject route
    readonly property bool needed: route.charged && !route.picking && !!route.charge && !Charge.lasts(route.charge, Prefs.carLeastStop, Prefs.carLeastEnd)
    property var found: null            // { stops: [{ a charger as in Chargers.beside, place, old, arrive, leave, seconds }], seconds, charging, metres, end, guessed }
    property string trouble: ""
    readonly property var stops: found ? found.stops : []
    readonly property bool fresh: stops.some(s => !s.old)       // else only how much to charge changes

    // Asked anew after a trouble (⌘R)
    function again() { if (trouble && asked) { trouble = ""; wait.restart() } }
    // The settings go along: their file may not have the charge just changed yet
    readonly property string asked: needed ? JSON.stringify({ places: route.places.map(p => ({ lat: p.lat, lng: p.lng })), way: route.index, values: Prefs.carValues }) : ""
    onAskedChanged: { found = null; trouble = ""; asker.drop(); if (asked) wait.restart(); else wait.stop() }
    Component.onCompleted: if (asked) wait.restart()
    // Once the hand has rested: the charge at the start is changed by fives, and each plan asks the public service for a way or more
    Timer {
        id: wait
        interval: 700
        onTriggered: asker.ask([root.asked], (d, error) => {
            root.trouble = error || d.trouble
            if (d && !d.trouble) root.found = d
        })
    }
    Ask { id: asker; command: ["python3", Quickshell.shellDir + "/../lib/chargeplan.py"] }
}
