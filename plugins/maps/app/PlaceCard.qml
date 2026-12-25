import QtQuick
import qs
import qs.kit

// The picked place over the map: its name and kind, and what OpenStreetMap knows of it (hours, phone, website …), only what
// it has. A line with something to do is a button: the website opens, the rest is copied.
AppFloatCard {
    id: root
    required property QtObject lookup
    property real room: 500             // the height it may take; more scrolls
    property QtObject chargers: null    // what a charging point has (Chargers)
    readonly property bool charging: !!chargers && chargers.isOne(lookup.place)
    property bool brief: false          // little room: the week's hours folded
    property var favourite: null        // the saved place, or the Place, it is
    readonly property bool saved: !!favourite && favourite.saved
    readonly property bool usual: !saved && !!favourite && !!favourite.which       // Home or Work
    readonly property var found: lookup.place || ({ name: "", kind: "", glyph: "map-pin", address: [], lat: 0, lng: 0 })
    // Under the name it was saved by, and then with the whole address: the found one leaves out what its own name says
    readonly property var place: !favourite || favourite.name === found.name ? found
        : Object.assign({}, found, { name: favourite.name, address: found.full && found.full.length ? found.full : found.address })
    readonly property var details: found.details || ({})
    readonly property string address: (place.address || []).join(", ")
    // What Copy gives: the whole of it, also what is the card's title already
    readonly property string fullAddress: (place.full || place.address || []).join(", ") || coordinates
    readonly property string coordinates: place.lat.toFixed(5) + ", " + place.lng.toFixed(5)

    signal copied(string text, string what)
    signal saveAsked()
    signal routeAsked()
    property bool stoppable: false      // a route is open, and this place isn't on it
    signal stopAsked()

    readonly property string website: {
        const its = charging && chargers.card ? (chargers.card.operators.find(o => /^https?:/.test(o.website)) || {}).website : ""
        return details.website || its || ""
    }
    function openWebsite() { if (!website) return false; Qt.openUrlExternally(website); return true }

    height: Math.min(room, body.height + 28)
    // Its clicks aren't the map's
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }

    component Fact: Item {
        id: fact
        property string glyph
        property string text
        property string tip: ""
        readonly property bool acts: tip !== ""
        signal clicked()
        visible: text !== ""
        width: parent ? parent.width : 0
        height: words.height + 10
        Rectangle { anchors.fill: parent; anchors.leftMargin: -8; anchors.rightMargin: -8; radius: 7; color: fact.acts && over.hovered ? root.c.hover : "transparent" }
        Text { y: 6; textFormat: Text.PlainText; text: Icons.g(fact.glyph); font.family: Icons.familyLight; font.pixelSize: 15; color: root.c.dim }
        Text {
            id: words
            x: 27; y: 5
            width: parent.width - x
            wrapMode: Text.Wrap; maximumLineCount: 6; elide: Text.ElideRight
            textFormat: Text.PlainText
            text: fact.text
            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        HoverHandler { id: over; enabled: fact.acts; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: fact.acts; onTapped: fact.clicked() }
        Tip { x: words.x; y: fact.height + 4; c: root.c; text: fact.tip; hovered: fact.acts && over.hovered }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.topMargin: 14; anchors.bottomMargin: 14
        contentHeight: body.height
        clip: interactive
        interactive: contentHeight > height + 1
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: flick; enabled: flick.interactive }
        Column {
            id: body
            x: 18
            width: flick.width - 36
            spacing: 2

            Item {
                width: parent.width
                height: head.height + 8
                Column {
                    id: head
                    width: parent.width - 32
                    spacing: 2
                    Text {
                        width: parent.width
                        wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                        textFormat: Text.PlainText
                        text: root.place.name
                        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
                    }
                    Item {
                        width: parent.width
                        height: kind.height
                        StarMark { id: star; visible: root.saved; anchors.verticalCenter: parent.verticalCenter; tint: root.c.primary }
                        Text {
                            id: kind
                            x: root.saved ? star.width + 6 : 0
                            width: parent.width - x
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            text: [root.saved ? "Favourite" : "", root.place.kind || (root.lookup.busy ? "Loading…" : ""), root.details.cuisine || ""].filter(t => t).join(" · ")
                            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
                        }
                    }
                }
                AppIconButton {
                    anchors.right: parent.right; anchors.rightMargin: -6
                    y: -2
                    c: root.c; glyph: "x"; tip: "Close"; keys: "Esc"; tipAlign: "right"
                    onClicked: root.lookup.close()
                }
            }
            Fact { glyph: "pencil-line"; text: root.saved ? root.favourite.note || "" : "" }
            Loader {
                width: parent.width
                active: root.charging; visible: active
                sourceComponent: ChargerFacts { width: parent ? parent.width : 0; c: root.c; chargers: root.chargers; topPadding: 4; bottomPadding: 8 }
            }
            Item {
                visible: !!root.details.hours
                width: parent.width
                height: times.height + 10
                Text { y: 6; textFormat: Text.PlainText; text: Icons.g("clock"); font.family: Icons.familyLight; font.pixelSize: 15; color: root.c.dim }
                PlaceHours {
                    id: times
                    x: 27; y: 5
                    width: parent.width - x
                    c: root.c
                    hours: root.details.hours || ({ raw: "", now: null, week: null, holiday: false })
                    unfolded: !root.brief
                }
            }
            Fact { glyph: "map-pin"; text: root.address; tip: "Copy the address"; onClicked: root.copied(root.fullAddress, "Address") }
            Repeater {
                model: root.details.phones || []
                delegate: Fact {
                    required property string modelData
                    glyph: "phone"; text: modelData; tip: "Copy the number"
                    onClicked: root.copied(modelData, "Number")
                }
            }
            Fact {
                glyph: "globe"; tip: "Open the website"
                text: root.website.replace(/^https?:\/\/(www\.)?/i, "").replace(/[/?#].*$/, "")
                onClicked: root.openWebsite()
            }
            Fact { glyph: "mail"; text: root.details.email || ""; tip: "Copy the email address"; onClicked: root.copied(root.details.email, "Email address") }
            Fact {
                glyph: "accessibility"
                text: ({ yes: "Wheelchair accessible", limited: "Partly wheelchair accessible", no: "Not wheelchair accessible" })[root.details.wheelchair] || ""
            }
            Fact { glyph: "wifi"; text: root.details.wifi ? "Wi-Fi" : "" }
            Fact { glyph: "info"; text: root.details.description || "" }
            Text {
                visible: root.lookup.trouble !== ""
                width: parent.width
                topPadding: 4; bottomPadding: 4
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.lookup.trouble
                color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            Item { width: 1; height: 8 }
            Flow {
                width: parent.width
                spacing: 8
                AppButton { visible: root.stoppable; c: root.c; glyph: "plus"; label: "Add stop"; tip: "Add to the route as a stop"; keys: "n"; tipAlign: "left"; onClicked: root.stopAsked() }
                AppButton { c: root.c; glyph: "route"; label: "Directions"; tip: "Directions to this place"; keys: "⇧R"; tipAlign: "left"; onClicked: root.routeAsked() }
                AppButton {
                    c: root.c; glyph: root.usual || root.saved ? "pencil" : "star"; label: root.usual ? "Change address" : root.saved ? "Edit" : "Save"
                    tip: root.usual ? "Choose a new address" : root.saved ? "Edit name, icon and note, or remove" : "Save to Favourites"; keys: "f"; tipAlign: "left"
                    onClicked: root.saveAsked()
                }
                AppButton { c: root.c; glyph: "copy"; label: "Copy address"; tip: "Copy the address"; keys: "c"; tipAlign: "left"; onClicked: root.copied(root.fullAddress, "Address") }
                AppButton { visible: root.website !== ""; c: root.c; glyph: "external-link"; label: "Website"; tip: "Open the website"; keys: "w"; tipAlign: "left"; onClicked: root.openWebsite() }
            }
            Text {
                topPadding: 10
                width: parent.width
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.coordinates
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption; font.features: { "tnum": 1 }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.copied(root.coordinates, "Coordinates") }
            }
        }
    }
}
