import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// A route's charging stop opened on the map (#6060, StopTile): what one decides by, how it is there now, the charge on coming and
// leaving and the time it takes. Proposed, it can be accepted alone or changed to another (ChargeSwap); on the route already,
// changed or removed. All there is of the charger is in its card (PlaceCard), a click on ⓘ away.
StopTile {
    id: root
    required property QtObject stops    // ChargeStops
    readonly property bool own: stops.place >= 0
    readonly property var s: stop || ({ name: "", kw: 0, state: "unknown", free: 0, total: 0, operators: [], arrive: null, leave: 0, seconds: null })
    now: stops.stop; hidden: stops.hidden
    about: "Plugs, prices and opening hours"
    onClosed: stops.close()
    onAsked: stops.chargers.pick({ lat: stop.lat, lng: stop.lng })
    function near(n) { const t = stops.words(n, s); return t[0].toUpperCase() + t.slice(1) + ", " + M.distance(n.metres, Prefs.imperial).replace(" ", "\u00a0") + " away" }
    function change() { swap.open(changer) }

    sign: ChargeSign { c: root.c; site: root.s }
    StopTile.Name { c: root.c; text: root.s.name }
    StopTile.Words {
        c: root.c
        visible: text !== ""
        text: (root.s.operators || []).filter(o => o !== root.s.name).join(", ")
        maximumLineCount: 1; elide: Text.ElideRight
    }
    StopTile.Words {
        c: root.c
        text: [Charge.said(root.s), root.s.price || ""].filter(t => t).join(" · ")
        color: Charge.tint(root.s.state, root.c)
    }
    // What was taken with it (SuggestStops): no stop of its own
    StopTile.Words {
        c: root.c
        visible: !!root.s.near
        text: !root.s.near ? "" : near(root.s.near)
        color: root.c.text
    }
    Row {
        width: parent.width
        topPadding: 8; bottomPadding: 10
        component Fact: StopTile.Fact { c: root.c; width: root.wide / 3 }
        Fact { title: "On arrival"; text: root.s.arrive === null ? "–" : root.s.arrive + " %"; tint: root.s.arrive !== null && Charge.low(root.s.arrive, Prefs.carLeastStop) ? root.c.warning : root.c.text }
        Fact { title: "Leaving"; text: root.s.leave + " %" }
        Fact { title: "Charging"; text: root.s.seconds === null ? "–" : "~" + M.duration(root.s.seconds) }
    }
    Row {
        spacing: 8
        AppButton {
            visible: !root.own
            c: root.c; strong: true; glyph: "check"; label: "Accept"; cap: "n"
            tip: "Add this stop to the route"; tipAlign: "left"
            enabled: root.stops.ready; opacity: enabled ? 1 : 0.5
            onClicked: root.stops.accept()
        }
        AppButton {
            id: changer
            c: root.c; glyph: root.stops.ready && !swap.busy ? "arrow-left-right" : "loader-circle"; busy: !root.stops.ready || swap.busy
            label: "Change"; cap: "⇧X"
            tip: "Choose another charger here"; tipAlign: "left"
            enabled: root.stops.ready && !swap.busy
            onClicked: root.change()
        }
        AppButton {
            visible: root.own
            c: root.c; glyph: "trash-2"; label: "Remove"; cap: "d"
            tip: "Remove from the route"; tipAlign: "left"
            onClicked: root.stops.remove()
        }
    }
    ChargeSwap { id: swap; c: root.c; stops: root.stops; map: root.map }
}
