import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: Favourites (the places saved, and your Places), and under them the places looked up last that aren't among
// them. Each row goes there. The rows are one list to the keys: Favourites first, then Recents. With a route open its places are
// on top (RoutePane), and while services are searched for they have the sidebar (ServiceList); its places, ways and what is under them are the rows then (RouteRows),
// but while a place is picked, when these give one.
AppSidebar {
    id: root
    required property QtObject favourites
    required property QtObject route
    required property QtObject chargers
    required property QtObject services
    property QtObject ideas: null       // SuggestStops
    required property QtObject traffic
    required property QtObject routeRows        // RouteRows
    property var rows: favourites.list      // with Home and Work without an address, { which, name, glyph, empty }
    signal routePicked(string kind, int index)      // one of a route's, by a click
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
    signal picked(int index)            // one of the others, by a click; the keys' pick comes through AppKeys
    signal menuAsked(var place, bool recent, point at)      // a right click: PlaceMenu, at a point of the window's
    title: "Maps"
    headed: !route.open || serving                 // a route's ends are no heading
    titleRightMargin: 1 + c.inset
    titleItems: AppIconButton { visible: root.route.open && !root.serving; c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipAlign: "right"; onClicked: root.route.close() }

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
            c: root.c; route: root.route; ideas: root.ideas; traffic: root.traffic; chargers: root.chargers; rows: root.routeRows
            active: root.activeFocus; wide: root.width > 400
            onShown: (kind, i) => root.routePicked(kind, i)
            onTurned: which => root.routeRows.turn(which)
            onRemoved: i => root.stopRemoved(i)
            onAddAsked: root.stopAsked()
            onReturnAsked: root.returnAsked()
            onChargingAsked: root.chargingAsked()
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
