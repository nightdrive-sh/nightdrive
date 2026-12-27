import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar while a route is open: its places (RoutePlaces), what can be put on it (AddStop) and how it is gone, the ways found,
// a line each (with stops the one, RouteOthers under it), and under them the rest of it (RouteFolds). While an end is picked only its top, over Favourites and Recents (MapsSidebar).
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property QtObject ideas: null       // SuggestStops
    required property QtObject traffic
    required property QtObject chargers
    required property QtObject rows     // RouteRows
    property QtObject keep: null        // RouteKeep
    property bool active: false         // the keys are on its rows
    property bool wide: false           // the narrow window's, as wide as that: room for the words of how it is gone
    readonly property bool found: !route.picking && !!route.way
    signal shown(string kind, int index)        // a row clicked
    signal turned(string which)
    signal removed(int index)           // one of the places
    signal addAsked()
    signal returnAsked()
    signal chargingAsked()
    spacing: 2

    component Words: Text {
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 4; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.body
    }
    Text {      // the name it is saved by
        visible: !!root.keep && root.keep.doc !== null && !root.route.picking
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset + 12; Layout.bottomMargin: 8
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: visible ? root.keep.doc.name + (root.keep.altered ? "  ·  changed" : "") : ""
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
    }
    RoutePlaces {
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset
        c: root.c; route: root.route
        index: root.rows.row.kind === "place" ? root.rows.row.i : -1; active: root.active
        onRemoved: i => root.removed(i)
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.topMargin: 6; Layout.bottomMargin: 6
        spacing: 6
        AddStop {
            visible: !root.route.picking
            c: root.c; route: root.route; ideas: root.ideas
            onAddAsked: root.addAsked()
            onReturnAsked: root.returnAsked()
        }
        AppIconButton { c: root.c; glyph: "arrow-up-down"; tip: "Reverse route"; keys: "b"; onClicked: root.route.swap() }
        Item { Layout.fillWidth: true }
        AppSegments {
            c: root.c; compact: !root.wide; glyphs: true; tipAlign: "right"
            options: [{ label: "Car", glyph: "car", tip: "By car", keys: "m" }, { label: "Bike", glyph: "bike", tip: "By bike", keys: "m" },
                      { label: "Walk", glyph: "footprints", tip: "On foot", keys: "m" }]
            current: root.route.modes.indexOf(root.route.mode)
            onPicked: i => root.route.go(root.route.modes[i])
        }
    }
    Words {     // why no stop is suggested
        text: root.found && root.ideas ? root.ideas.trouble : ""
        color: root.c.warning; font.pixelSize: Theme.size.small
    }
    Words {
        text: root.route.picking ? "" : root.route.trouble || (root.route.busy ? "Finding a route…" : "")
        color: root.route.trouble ? root.c.danger : root.c.dim
    }

    // The ways: the first is Valhalla's best, by more than its time (turns, quiet streets)
    Repeater {
        model: root.route.picking ? [] : root.route.routes
        delegate: RouteWay {
            required property int index
            c: root.c; route: root.route; at: index
            selected: root.active && root.rows.row.kind === "way" && root.rows.row.i === index
            active: root.active
            onClicked: root.shown("way", index)
        }
    }
    Loader {
        Layout.fillWidth: true
        active: root.route.picked.folded; visible: active
        sourceComponent: RouteOthers {
            c: root.c; route: root.route; rows: root.rows; active: root.active
            onShown: (kind, i) => root.shown(kind, i)
            onTurned: which => root.turned(which)
        }
    }
    Loader {
        Layout.fillWidth: true
        active: root.found && !!root.keep && root.keep.news.length > 0; visible: active
        sourceComponent: RouteNews { c: root.c; keep: root.keep }
    }
    Loader {
        Layout.fillWidth: true
        active: root.found; visible: active
        sourceComponent: RouteFolds {
            c: root.c; route: root.route; traffic: root.traffic; chargers: root.chargers; rows: root.rows; active: root.active
            onShown: (kind, i) => root.shown(kind, i)
            onTurned: which => root.turned(which)
            onChargingAsked: root.chargingAsked()
        }
    }
}
