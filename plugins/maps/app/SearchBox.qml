import QtQuick
import qs.kit

// The search over the map: a PlaceFinder on a card of its own
AppFloatCard {
    id: root
    required property QtObject lookup
    required property QtObject favourites
    property alias view: finder.view
    property alias field: finder.field      // AppKeys' search
    property alias room: finder.room
    property alias offers: finder.offers
    property alias hint: finder.hint
    property alias routes: finder.routes
    property alias kinds: finder.kinds
    property alias kindsOf: finder.kindsOf
    property alias tripsOf: finder.tripsOf
    property alias kindUse: finder.kindUse
    readonly property alias shown: finder.shown
    readonly property alias index: finder.index
    readonly property alias open: finder.open
    signal picked(var place)
    signal kindPicked(var kind)
    signal tripPicked(var trip)
    signal routeAsked()
    function find(text, near) { finder.find(text, near) }
    // Words from elsewhere (⌘K), looked up as if typed here, the cursor after them
    function look(text) { field.forceActiveFocus(); field.text = text; Qt.callLater(() => field.cursorPosition = text.length) }
    height: finder.height
    PlaceFinder {
        id: finder
        c: root.c; lookup: root.lookup; favourites: root.favourites
        width: parent.width
        onPicked: place => root.picked(place)
        onKindPicked: kind => root.kindPicked(kind)
        onTripPicked: trip => root.tripPicked(trip)
        onRouteAsked: root.routeAsked()
    }
}
