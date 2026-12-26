import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// Under an open route's ways in the sidebar (#6075): a row for each matter of the one picked, closed one line of how it is, and what
// is under it once opened, one at a time (RouteRows.side). Charging: the charge at the start, the stops proposed and all the chargers
// on the way; the traffic's disturbances, when there are any; and the steps.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    required property QtObject traffic
    required property QtObject chargers
    required property QtObject rows     // RouteRows
    property bool active: false
    signal shown(string kind, int index)
    signal turned(string which)
    signal chargingAsked()
    spacing: 2

    function under(kind) { return rows.row.kind === kind ? rows.row.i : -1 }
    readonly property QtObject plan: route.plan
    readonly property bool needed: !!plan && plan.needed
    readonly property bool lacks: needed && plan.stops.length > 0       // there are stops to take, or to charge otherwise at

    component Fold: RouteFold {
        property string which
        c: root.c
        open: root.rows.side === which
        // The keys' row only while they are there: a click on one is no pick
        selected: root.active && root.rows.row.kind === "fold" && root.rows.row.i === which
        active: root.active
        onTurned: root.turned(which)
    }
    component Under: Loader { Layout.fillWidth: true; Layout.bottomMargin: 8; visible: active }

    Rectangle { Layout.fillWidth: true; Layout.topMargin: 12; Layout.bottomMargin: 6; implicitHeight: 1; color: root.c.line }

    Fold {
        visible: root.route.charged
        which: "charging"; open: root.rows.inCharging
        glyph: "ev-charger"; name: "Charging"; tip: "charging"
        glyphColor: root.needed ? root.c.danger : root.c.dim
        readonly property int added: root.route.charging.filter(s => s).length
        readonly property var charge: root.route.charge
        sub: !root.needed ? "" : root.plan.trouble ? "No stops to propose" : !root.plan.found ? "Finding charging stops…" : !root.lacks ? "No need to charge on the way"
            : words(root.plan.stops.length, root.plan.found.charging)
        value: root.needed || !charge ? "" : added && charge.charging ? words(added, charge.charging) : "About " + charge.at[charge.at.length - 1] + " % on arrival"
        function words(many, seconds) { return many + (many === 1 ? " stop, " : " stops, ") + M.duration(seconds) }
        AppButton {
            visible: root.needed && root.plan.found !== null
            implicitHeight: 26
            c: root.c; strong: true
            glyph: !root.needed || root.plan.fresh ? "plus" : "check"
            label: !root.needed || root.plan.fresh ? (root.needed && root.plan.stops.length === 1 ? "Add stop" : "Add stops") : "Update"
            tip: !root.needed || root.plan.fresh ? "Add the charging stops proposed" : "Update charging on the route"; keys: "⇧N"
            onClicked: root.chargingAsked()
        }
    }
    Under {
        active: root.route.charged && root.rows.inCharging
        sourceComponent: ColumnLayout {
            spacing: 2
            CarCharge { Layout.fillWidth: true; Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.bottomMargin: 2; c: root.c }
            Loader {
                Layout.fillWidth: true
                active: root.needed; visible: active
                sourceComponent: ChargeProposal {
                    c: root.c; plan: root.plan
                    at: root.under("stop"); active: root.active
                    onShown: i => root.shown("stop", i)
                }
            }
            Fold {
                which: "chargers"
                glyph: "list"; name: "All chargers on the way"; tip: "chargers"; keys: "e"
                value: open && root.chargers.beside ? String(root.chargers.beside.sites.length) : ""
            }
            Loader {                    // made only when asked for: a long way has a hundred of them
                Layout.fillWidth: true
                active: root.rows.charging; visible: active
                sourceComponent: RouteChargers {
                    c: root.c; chargers: root.chargers
                    at: root.under("charger"); active: root.active
                    onShown: i => root.shown("charger", i)
                }
            }
        }
    }

    Fold {
        readonly property var first: root.traffic.rows[0] || null
        readonly property int rest: root.traffic.rows.length - 1
        visible: first !== null
        which: "traffic"; tip: "accidents and road works"
        glyph: first ? root.traffic.kindOf(first).glyph : ""; glyphColor: first ? root.traffic.tint(first, root.c) : root.c.dim
        name: !first ? "" : root.traffic.kindOf(first).label + (rest > 0 ? " and " + rest + " more" : "")
        value: first ? M.distance(first.metres, Prefs.imperial) : ""
    }
    Under {
        active: root.traffic.rows.length > 0 && root.rows.side === "traffic"
        sourceComponent: RouteTraffic {
            c: root.c; traffic: root.traffic
            at: root.under("jam"); active: root.active
            onShown: i => root.shown("jam", i)
        }
    }
    // Why there is less than all of them told: seen without opening anything, as with none on the way there is nothing to open
    Text {
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 4; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.traffic.words
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }

    Fold {
        which: "steps"
        glyph: "list"; name: "Steps"; tip: "steps"; keys: "⇧S"
        value: root.route.way ? M.distance(root.route.way.metres, Prefs.imperial) : ""
    }
    Under {
        active: root.rows.side === "steps"
        sourceComponent: RouteSteps { c: root.c; route: root.route; active: root.active; onShown: i => root.shown("step", i) }
    }
}
