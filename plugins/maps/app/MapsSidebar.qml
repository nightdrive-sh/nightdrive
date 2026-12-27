import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Beside the map: Favourites (the places saved, and your Places), the routes saved, and under them the places looked up last that aren't among
// them. Each row goes there; a long list folds, and a favourite is dragged to its place. What the rows are is SideRows'. With a route open its places are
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
    required property QtObject rows             // SideRows
    signal routePicked(string kind, int index)      // one of a route's, by a click
    readonly property bool serving: services.on
    readonly property bool steps: route.open && !route.picking && !serving
    readonly property bool own: !steps && !serving      // Favourites and Recents show
    property QtObject keep: null        // RouteKeep
    signal saveAsked()                  // the open route
    property int index: -1              // the row picked, in both
    signal stopRemoved(int index)       // one of the route's places
    signal stopAsked()                  // another is wanted
    signal chargingAsked()              // the charging stops proposed are wanted
    signal returnAsked()                // the way back to its start too
    signal picked(int index)            // one of the others, by a click; the keys' pick comes through AppKeys
    signal turned(QtObject list)        // a click on its More…
    signal menuAsked(var place, bool recent, point at)      // a right click: PlaceMenu, at a point of the window's
    title: "Maps"
    headed: !route.open || serving                 // a route's ends are no heading
    titleRightMargin: 1 + c.inset
    titleItems: [
        AppIconButton {
            readonly property bool same: !!root.keep && root.keep.doc !== null && !root.keep.altered
            visible: root.steps
            c: root.c; glyph: same ? "bookmark-check" : "bookmark"; tip: same ? "Rename or remove the saved route" : root.keep && root.keep.doc ? "Save the changes" : "Save route"
            keys: "f"; tipAlign: "right"
            onClicked: root.saveAsked()
        },
        AppIconButton { visible: root.route.open && !root.serving; c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipAlign: "right"; onClicked: root.route.close() }
    ]

    component Row: ColumnLayout {
        id: entry
        required property var modelData
        required property int index
        property QtObject list          // FoldList
        readonly property bool held: list === root.lifting && root.lifted === index
        Layout.fillWidth: true
        z: held ? 1 : 0
        AppNavRow {
            id: row
            readonly property int at: root.rows.from(entry.list) + entry.index
            readonly property var place: entry.modelData
            c: root.c
            glyph: place.glyph || "map-pin"; label: place.empty ? "Add " + place.which + " address" : place.name
            quiet: place.empty === true
            selected: root.index === at
            active: root.activeFocus
            onClicked: root.picked(at)
            // While an end of a route is picked, a row is only that
            AppRightTap { onTapped: point => { if (!root.route.open) root.menuAsked(row.place, entry.list === root.rows.late, point.scenePosition) } }
            // Dragged to its place; the others make room. On the row, as the slide's is on its entry (ListSlide leaves out what has one)
            dropTarget: entry.held
            transform: Translate {
                y: entry.held ? root.pulled : entry.list !== root.lifting ? 0
                    : entry.index > root.lifted && entry.index <= root.target ? -root.rowStep : entry.index < root.lifted && entry.index >= root.target ? root.rowStep : 0
            }
            Rectangle { visible: entry.held; z: -1; anchors.fill: parent; radius: row.radius; color: Qt.lighter(root.c.solid, 1.2) }
            DragHandler {
                target: null
                enabled: entry.list.moves && !row.place.which
                xAxis.enabled: false
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                cursorShape: Qt.ClosedHandCursor
                onActiveChanged: if (active) root.lift(entry); else if (entry.held) root.letGo()
                onActiveTranslationChanged: if (active && entry.held) { root.moved = activeTranslation.y; root.pointer = centroid.scenePosition }
            }
        }
    }
    // The drag. Its rows made anew under it (a sync), it ends with nothing moved
    property QtObject lifting: null     // the list
    property int lifted: -1             // the row dragged, and where it would go
    property int target: -1
    property real moved: 0              // by the pointer, and with the rows scrolled under it
    property real scrolledFrom: 0
    property point pointer
    readonly property real pulled: moved + scrolledTo - scrolledFrom
    readonly property int rowStep: (c.compact ? 32 : 36) + spacing       // AppNavRow's
    onPulledChanged: aim()
    function lift(row) {
        scrolledFrom = scrolledTo; moved = 0
        pointer = row.mapToItem(null, 0, row.height / 2)
        lifted = target = row.index
        lifting = row.list
    }
    function aim() {
        if (!lifting) return
        const first = lifting.rows.findIndex(p => !p.which)
        // In a folded list not past the picked one's row, which isn't in its own place there
        const last = lifting.extra >= 0 && lifted < lifting.most ? lifting.most - 1 : lifting.rows.length - 1
        target = Math.max(first, Math.min(last, lifted + Math.round(pulled / rowStep)))
    }
    function letGo() {
        const from = lifted, to = target
        settle()
        if (from !== to) Qt.callLater(rows.drop, from, to)       // the rows are made anew by it, the dragged one too
    }
    Connections { target: root.rows.saved; function onRowsChanged() { root.settle(); Qt.callLater(slide.play) } }
    onOwnChanged: settle()
    function settle() { lifting = null; lifted = target = -1 }
    // At the edge of what shows, the rest of the list comes
    Timer {
        running: root.lifting !== null; repeat: true; interval: 16
        onTriggered: {
            const y = root.mapFromItem(null, root.pointer.x, root.pointer.y).y, edge = 36
            const over = y < root.contentTop + edge ? y - root.contentTop - edge : y > root.height - edge ? y - root.height + edge : 0
            if (over) root.scrollBy(Math.max(-10, Math.min(10, over / 4)))
        }
    }
    // Moved by the keys, it slides there
    ListSlide { id: slide; rows: savedRows.parent; key: item => item.modelData && item.list === root.rows.saved ? item.modelData.key || item.modelData.which : undefined }
    Connections { target: root.rows; function onMoving(key) { slide.remember(key) } }

    // The row under a list that has more than it shows
    component More: AppNavRow {
        property QtObject list
        visible: root.own && list.more
        c: root.c
        glyph: list.open ? "chevron-up" : "chevron-down"; label: list.open ? "Show fewer" : "More…"
        count: list.open ? "" : list.rest
        quiet: true
        selected: root.index === root.rows.from(list) + list.count - 1
        active: root.activeFocus
        onClicked: root.turned(list)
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
            c: root.c; route: root.route; ideas: root.ideas; traffic: root.traffic; chargers: root.chargers; rows: root.routeRows; keep: root.keep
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
        id: savedRows
        model: root.own ? root.rows.saved.rows : []
        delegate: Row { list: root.rows.saved }
    }
    More { list: root.rows.saved }
    Hint {
        visible: root.own && root.favourites.seen && !root.favourites.list.length       // Home or Work is one too
        title: "No favourites yet."
        text: "Save a place with f to see it here."
    }
    AppNavSection { visible: root.own && root.rows.routes.all.length > 0; c: root.c; text: "Routes" }
    Repeater {
        model: root.own ? root.rows.routes.rows : []
        delegate: Row { list: root.rows.routes }
    }
    More { list: root.rows.routes }
    AppNavSection { visible: root.own; c: root.c; text: "Recents" }
    Repeater {
        model: root.own ? root.rows.late.rows : []
        delegate: Row { list: root.rows.late }
    }
    More { list: root.rows.late }
    Hint {
        visible: root.own && !root.rows.late.all.length
        title: "No recent places."
        text: "Search with / or click the map."
    }
    Item { Layout.fillHeight: true }
}
