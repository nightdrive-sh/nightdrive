import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: Favourites (the places saved, and your Places), and under them the places looked up last that aren't among
// them. Each row goes there. The rows are one list to the keys: Favourites first, then Recents. With a route open its ends are
// on top (RoutePane); its ways and steps are the rows then, but while an end is picked, when these give one.
AppSidebar {
    id: root
    required property QtObject favourites
    required property QtObject route
    required property QtObject chargers
    property bool charging: false       // a route's chargers show in its steps' place
    property var rows: favourites.list      // with Home and Work without an address, { which, name, glyph, empty }
    signal sideAsked(bool charging)
    signal addressAsked(string which)
    readonly property bool steps: route.open && !route.picking
    property var recents: []            // [{ place, at }], at: its place in Lookup's
    property int index: -1              // the row picked, in both
    readonly property int saved: rows.length
    signal picked(int index)            // by a click; the keys' pick comes through AppKeys
    signal removed(var place)           // the place, not its row: a sync may change the rows under an open menu
    signal edited(var favourite)
    signal placeAsked(var favourite)
    signal cleared()
    title: "Maps"
    headed: !route.open                 // a route's ends are no heading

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
        AppRightTap { onTapped: point => menu.openFor(row.at, row.place, point.scenePosition) }
    }
    component Hint: AppEmpty {
        c: root.c
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 6; Layout.bottomMargin: 6
        room: root.width - 40
        size: Theme.size.small
    }

    RoutePane {
        visible: root.route.open
        c: root.c; route: root.route
        index: root.steps ? root.index : -1; active: root.activeFocus
        onShown: i => root.picked(i)
    }
    AppSegments {
        visible: root.steps && root.chargers.byCar && !!root.route.way
        Layout.leftMargin: root.c.inset; Layout.topMargin: 10; Layout.bottomMargin: 2
        c: root.c
        options: [{ label: "Steps", tip: "What to do on the way" }, { label: "Chargers", tip: "Charging points on the way", keys: "e" }]
        current: root.charging ? 1 : 0
        onPicked: i => root.sideAsked(i === 1)
    }
    Loader {                            // made only when asked for: a long way has a hundred of them
        Layout.fillWidth: true
        active: root.steps && root.charging; visible: active
        sourceComponent: RouteChargers {
            c: root.c; chargers: root.chargers
            at: root.index - root.route.routes.length; active: root.activeFocus
            onShown: i => root.picked(root.route.routes.length + i)
        }
    }
    RouteSteps {
        visible: root.steps && !root.charging
        c: root.c; route: root.route
        active: root.activeFocus
        onShown: i => root.picked(root.route.routes.length + i)
    }
    AppNavSection { visible: !root.steps; c: root.c; text: "Favourites" }
    Repeater {
        model: root.steps ? [] : root.rows
        delegate: Row {
            required property var modelData
            required property int index
            at: index
            place: modelData
            // It is one of your Places too: Remind, Schedule and the phone know it
            countGlyph: modelData.place ? "radius" : ""
        }
    }
    Hint {
        visible: !root.steps && root.favourites.loaded && !root.favourites.list.length       // Home or Work is one too
        title: "No favourites yet."
        text: "Save on a place's card, or f, keeps it here."
    }
    AppNavSection { visible: !root.steps; c: root.c; text: "Recents" }
    Repeater {
        model: root.steps ? [] : root.recents
        delegate: Row {
            required property var modelData
            required property int index
            at: root.saved + index
            place: modelData.place
        }
    }
    Hint {
        visible: !root.steps && !root.recents.length
        title: "Nothing looked up yet."
        text: "Search with /, or click a place on the map."
    }
    Item { Layout.fillHeight: true }

    AppMenu {
        id: menu
        property var place: null
        c: root.c
        search: false; menuWidth: 240
        function openFor(i, p, at) {
            place = p
            // While an end of a route is picked, a row is only that
            if (root.route.open) return
            const address = [{ text: p.empty ? "Add address" : "Change address", glyph: "map-pin", act: "address" }]
            const items = p.empty ? address
                : p.which && !p.saved ? address.concat([{ text: "Remove address", glyph: "trash-2", keys: "d", act: "remove" }])
                : i >= root.saved ? [{ text: "Remove from Recents", glyph: "x", keys: "d", act: "remove" }, { text: "Clear Recents", glyph: "trash-2", act: "clear" }]
                : !p.saved ? [{ text: "Save to Favourites", glyph: "star", act: "edit" }]
                : [{ text: "Name, icon and note", glyph: "pencil", keys: "r", act: "edit" }]
                    .concat(p.which ? address : [], p.place ? [] : [{ text: "Make it a Place", glyph: "radius", act: "place" }],
                            [{ text: "Remove from Favourites", glyph: "trash-2", keys: "d", act: "remove" }])
            openAt(root, root.mapFromItem(null, at.x, at.y), items)
        }
        onPicked: item => {
            if (item.act === "clear") root.cleared()
            else if (item.act === "address") root.addressAsked(place.which)
            else if (item.act === "edit") root.edited(place)
            else if (item.act === "place") root.placeAsked(place)
            else root.removed(place)
        }
    }
}
