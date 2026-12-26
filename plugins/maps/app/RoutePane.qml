import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The sidebar's top while a route is open: its places (RoutePlaces), how, and the ways found. Under it come its steps
// (RouteSteps) or chargers (RouteChargers), once opened, or Favourites and Recents while an end is picked (MapsSidebar).
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property QtObject ideas: null       // SuggestStops
    required property QtObject traffic
    property int index: -1              // the row of the sidebar's the keys are on
    property bool active: false
    readonly property int ways: route.places.length      // the rows before the ways
    readonly property int jams: ways + route.routes.length      // and before the traffic's, then the charging stops
    readonly property int planned: jams + traffic.count
    signal shown(int index)
    signal removed(int index)           // one of the places
    signal addAsked()
    signal returnAsked()
    signal chargingAsked()
    spacing: 2

    RowLayout {
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset
        spacing: 4
        RoutePlaces {
            c: root.c; route: root.route
            index: root.index; active: root.active
            onRemoved: i => root.removed(i)
            onAddAsked: root.addAsked()
            onReturnAsked: root.returnAsked()
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 4
            spacing: 14
            Layout.preferredWidth: 26
            AppIconButton { c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipAlign: "right"; onClicked: root.route.close() }
            AppIconButton { c: root.c; glyph: "arrow-up-down"; tip: "Reverse route"; keys: "b"; tipAlign: "right"; onClicked: root.route.swap() }
        }
    }
    AppSegments {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.topMargin: 6; Layout.bottomMargin: 6
        c: root.c; glyphs: true; fills: true
        options: [{ label: "Car", glyph: "car", tip: "By car", keys: "m" }, { label: "Bike", glyph: "bike", tip: "By bike", keys: "m" },
                  { label: "Walk", glyph: "footprints", tip: "On foot", keys: "m" }]
        current: root.route.modes.indexOf(root.route.mode)
        onPicked: i => root.route.go(root.route.modes[i])
    }
    CarCharge {
        visible: root.route.charged && !root.route.picking
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.bottomMargin: 4
        c: root.c
    }
    Text {
        readonly property string said: root.route.picking ? "" : root.route.trouble || (root.route.busy ? "Finding a route…" : "")
        visible: said !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 8
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: said
        color: root.route.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
    }

    // The ways: the first is Valhalla's best, by more than its time (turns, quiet streets)
    Repeater {
        model: root.route.picking ? [] : root.route.routes
        delegate: AppNavRow {
            id: way
            required property var modelData
            required property int index
            readonly property bool taken: root.route.index === index
            c: root.c
            glyph: ({ car: "car", bike: "bike", foot: "footprints" })[root.route.mode]
            glyphColor: taken ? root.c.accent : root.c.dim
            readonly property var charge: root.route.charges[index] || null
            readonly property int atStops: charge && charge.charging || 0       // seconds of charging on the way
            implicitHeight: charge ? words.height + 16 : 50
            selected: root.index === root.ways + index
            active: root.active
            onClicked: root.shown(root.ways + index)
            Column {
                id: words
                anchors { left: parent.left; leftMargin: 40; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                component Line: Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font }
                Line {
                    text: M.duration(way.modelData.seconds + way.atStops) + "  ·  " + M.distance(way.modelData.metres, Prefs.imperial)
                    color: way.taken ? root.c.title : root.c.text; font.pixelSize: Theme.size.text; font.weight: way.taken ? Theme.weight.demibold : Theme.weight.normal
                    font.features: { "tnum": 1 }
                }
                Line {
                    visible: text !== ""
                    text: [way.modelData.via ? "Via " + way.modelData.via : "", way.modelData.toll ? "toll" : "", way.modelData.ferry ? "ferry" : ""].filter(t => t).join(" · ")
                    color: root.c.dim; font.pixelSize: Theme.size.small
                }
                // An estimate, and said as one
                Line {
                    visible: way.charge !== null
                    wrapMode: Text.Wrap; elide: Text.ElideNone
                    readonly property var percent: way.charge ? way.charge.at[way.charge.at.length - 1] : 0
                    text: !way.charge ? "" : (percent === null ? "Not enough charge: about " + M.distance(Charge.rough(way.charge.out), Prefs.imperial) : "About " + percent + " % on arrival")
                        + (way.atStops ? " · " + M.duration(way.atStops) + " charging" : "")
                        + (Prefs.winter ? " · winter +" + Prefs.carWinter + " %" : "")
                    color: percent === null ? root.c.danger : Charge.low(percent, Prefs.carLeastEnd) ? root.c.warning : root.c.dim; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                }
            }
        }
    }
    Loader {
        Layout.fillWidth: true
        active: !root.route.picking && !!root.route.way && (root.traffic.count > 0 || root.traffic.words !== ""); visible: active
        sourceComponent: RouteTraffic {
            c: root.c; traffic: root.traffic
            at: root.index - root.jams; active: root.active
            onShown: i => root.shown(root.jams + i)
        }
    }
    Loader {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 8; Layout.bottomMargin: 4
        active: !!root.ideas && !root.route.picking && !!root.route.way; visible: active
        sourceComponent: SuggestBar { c: root.c; ideas: root.ideas }
    }
    // Made only when the charge doesn't last
    Loader {
        Layout.fillWidth: true
        active: !!root.route.plan && root.route.plan.needed; visible: active
        sourceComponent: ChargeProposal {
            c: root.c; plan: root.route.plan
            at: root.index - root.planned; active: root.active
            onShown: i => root.shown(root.planned + i)
            onAdded: root.chargingAsked()
        }
    }
}
