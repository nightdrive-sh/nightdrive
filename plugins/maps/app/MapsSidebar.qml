import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: Favourites (the places saved, and your Places), and under them the places looked up last that aren't among
// them. Each row goes there. The rows are one list to the keys: Favourites first, then Recents. With a route open its places are
// on top (RoutePane), and while services are searched for they have the sidebar (ServiceList); its places, ways and steps are the rows then (RouteHands), but while a place is picked, when these give one.
AppSidebar {
    id: root
    required property QtObject favourites
    required property QtObject route
    required property QtObject chargers
    required property QtObject services
    property QtObject ideas: null       // SuggestStops
    required property QtObject traffic
    property string side: ""           // what of a route's is open under its ways: "steps", "chargers" or "" (RouteHands)
    property var rows: favourites.list      // with Home and Work without an address, { which, name, glyph, empty }
    signal sideAsked(string which)      // a click on one of them: opened, or the open one closed
    readonly property bool serving: services.on
    readonly property bool steps: route.open && !route.picking && !serving
    readonly property bool own: !steps && !serving      // Favourites and Recents show
    property var recents: []            // [{ place, at }], at: its place in Lookup's
    property int index: -1              // the row picked, in both
    readonly property int saved: rows.length
    signal stopRemoved(int index)       // one of the route's places
    signal stopAsked()                  // another is wanted
    signal chargingAsked()              // the charging stops proposed are wanted
    signal returnAsked()                // the way back to its start too
    readonly property int under: route.places.length + route.routes.length + traffic.count + route.planned.length     // where the steps begin among the rows
    signal picked(int index)            // by a click; the keys' pick comes through AppKeys
    signal menuAsked(var place, bool recent, point at)      // a right click: PlaceMenu, at a point of the window's
    title: "Maps"
    headed: !route.open || serving                 // a route's ends are no heading

    component Row: AppNavRow {
        id: row
        property int at: -1
        property var place: ({})
        c: root.c
        glyph: place.glyph || "map-pin"; label: place.empty ? "Add " + place.which + " address" : place.name
        quiet: place.empty === true
        selected: root.index === at
        active: root.activeFocus
        onClicked: root.picked(at)
        // While an end of a route is picked, a row is only that
        AppRightTap { onTapped: point => { if (!root.route.open) root.menuAsked(row.place, row.at >= root.saved, point.scenePosition) } }
    }
    component Hint: AppEmpty {
        c: root.c
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 6; Layout.bottomMargin: 6
        room: root.width - 40
        size: Theme.size.small
    }

    Loader {
        Layout.fillWidth: true
        active: root.serving; visible: active
        sourceComponent: ServiceList { c: root.c; services: root.services; active: root.activeFocus; onShown: i => root.picked(i) }
    }
    // A route's parts are made with the first route, and kept
    component Part: Loader {
        property bool shows: false
        onShowsChanged: if (shows) active = true
        Layout.fillWidth: true
        active: false; visible: shows
    }
    Part {
        shows: root.route.open && !root.serving
        sourceComponent: RoutePane {
            c: root.c; route: root.route; ideas: root.ideas; traffic: root.traffic
            index: root.steps ? root.index : -1; active: root.activeFocus
            onShown: i => root.picked(i)
            onRemoved: i => root.stopRemoved(i)
            onAddAsked: root.stopAsked()
            onReturnAsked: root.returnAsked()
            onChargingAsked: root.chargingAsked()
        }
    }
    Part {
        shows: root.steps && !!root.route.way
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.topMargin: 10; Layout.bottomMargin: 2
        sourceComponent: AppSegments {
            c: root.c; glyphs: true; fills: true        // as RoutePane's switch above it, so the two line up
            options: [{ label: "Steps", glyph: "list", tip: "Step-by-step directions", keys: "⇧S" }, { label: "Chargers", glyph: "ev-charger", tip: "Charging points along the route", keys: "e" }].slice(0, root.route.charged ? 2 : 1)
            current: ["steps", "chargers"].indexOf(root.side)
            onPicked: i => root.sideAsked(["steps", "chargers"][i])
        }
    }
    Loader {                            // made only when asked for: a long way has a hundred of them
        Layout.fillWidth: true
        active: root.steps && root.side === "chargers" && root.route.charged && !!root.route.way; visible: active
        sourceComponent: RouteChargers {
            c: root.c; chargers: root.chargers
            at: root.index - root.under; active: root.activeFocus
            onShown: i => root.picked(root.under + i)
        }
    }
    Part {
        shows: root.steps && root.side === "steps"
        sourceComponent: RouteSteps {
            c: root.c; route: root.route
            active: root.activeFocus
            onShown: i => root.picked(root.under + i)
        }
    }
    AppNavSection { visible: root.own; c: root.c; text: "Favourites" }
    Repeater {
        model: root.own ? root.rows : []
        delegate: Row {
            required property var modelData
            required property int index
            at: index
            place: modelData
        }
    }
    Hint {
        visible: root.own && root.favourites.seen && !root.favourites.list.length       // Home or Work is one too
        title: "No favourites yet."
        text: "Save a place with f to see it here."
    }
    AppNavSection { visible: root.own; c: root.c; text: "Recents" }
    Repeater {
        model: root.own ? root.recents : []
        delegate: Row {
            required property var modelData
            required property int index
            at: root.saved + index
            place: modelData.place
        }
    }
    Hint {
        visible: root.own && !root.recents.length
        title: "No recent places."
        text: "Search with / or click the map."
    }
    Item { Layout.fillHeight: true }
}
