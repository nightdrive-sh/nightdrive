import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "Stops.js" as Stops

// A route's places in the sidebar: where from, the stops, where to, each with the letter it has on the map. A click picks
// another in its place; a drag, or ⌥ ↑ ↓, moves it; a stop, or an end while there are stops, goes with its ✕ or d, or a right
// click's menu.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property int index: -1              // the row the keys are on
    property bool active: false
    signal removed(int index)
    signal addAsked()
    signal returnAsked()
    spacing: 6

    readonly property bool adding: route.picking === "stop" && route.slot === route.stops.length
    // With the one being added in its place before the end
    readonly property var rows: adding ? route.places.slice(0, -1).concat([null], route.places.slice(-1)) : route.places
    readonly property int asked: route.picking === "from" ? 0 : route.picking === "stop" ? route.slot + 1 : route.picking ? rows.length - 1 : -1
    readonly property bool still: route.picking !== ""      // nothing is moved or removed while a place is picked
    property int lifted: -1             // the row dragged, and where it would go
    property int target: -1
    readonly property int step: 34 + spacing
    onRowsChanged: { lifted = -1; target = -1 }

    Repeater {
        model: root.rows
        delegate: Rectangle {
            id: row
            required property var modelData
            required property int index
            readonly property bool picked: root.asked === index
            readonly property bool under: root.index === index && !root.still
            readonly property bool first: index === 0
            readonly property bool last: index === root.rows.length - 1
            readonly property bool held: root.lifted === index
            readonly property string label: modelData ? modelData.name : ""     // AppSidebar's rowPicked
            Layout.fillWidth: true
            implicitHeight: 34
            radius: 8
            z: held ? 1 : 0
            color: held ? Qt.lighter(root.c.solid, 1.2) : picked || under ? root.c.sel : over.hovered ? root.c.hover : "transparent"
            border.color: picked || held ? root.c.primary : under && root.active ? root.c.frame : root.c.line
            border.width: under && root.active && !picked ? 2 : 1
            onUnderChanged: if (under) for (let p = parent; p; p = p.parent) if (p.rowPicked) { p.rowPicked(row, false); return }
            // The others make room for the one dragged
            transform: Translate {
                y: row.held ? drag.activeTranslation.y : root.lifted < 0 ? 0
                    : row.index > root.lifted && row.index <= root.target ? -root.step : row.index < root.lifted && row.index >= root.target ? root.step : 0
            }
            Rectangle {
                id: badge
                x: 9; anchors.verticalCenter: parent.verticalCenter
                width: 20; height: 20; radius: 10
                color: row.modelData ? root.c.primary : "transparent"
                border.color: row.modelData ? root.c.primary : root.c.dim
                Text {
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: Stops.letter(row.index)
                    color: row.modelData ? root.c.solid : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold
                }
            }
            Text {
                anchors { left: badge.right; leftMargin: 10; right: parent.right; rightMargin: (gone.visible ? 34 : there.text ? there.width + 18 : 10) + (also.visible ? 20 : 0); verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: row.modelData ? row.modelData.name : row.picked ? "Search or click the map" : row.first ? "Choose a start" : "Choose a destination"
                color: row.modelData ? root.c.text : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
            }
            // What was taken with the stop (SuggestStops): a restaurant beside the charger
            Text {
                id: also
                visible: !!row.modelData && !!row.modelData.near
                anchors { right: parent.right; rightMargin: gone.visible ? 34 : there.text ? there.width + 18 : 10; verticalCenter: parent.verticalCenter }
                textFormat: Text.PlainText
                text: visible ? Icons.g(row.modelData.near.glyph || "map-pin") : ""
                color: root.c.accent; font.family: Icons.familyLight; font.pixelSize: 13
                HoverHandler { id: alsoOver }
                Tip { y: parent.height + 8; c: root.c; text: also.visible ? row.modelData.near.name : ""; hovered: alsoOver.hovered }
            }
            // The charge there, in the user's electric car; the start's is under the places, where it is set
            Text {
                id: there
                readonly property var percent: root.route.charge && !root.still && row.index > 0 ? root.route.charge.at[row.index] : undefined
                readonly property var stop: percent !== undefined && root.route.charge.there ? root.route.charge.there[row.index] : null     // to charge at
                readonly property int least: row.last ? Prefs.carLeastEnd : stop ? Prefs.carLeastStop : Math.min(Prefs.carLeastEnd, Prefs.carLeastStop)
                visible: text !== "" && !gone.visible
                anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                textFormat: Text.PlainText
                text: percent === undefined ? "" : percent === null ? "No charge" : stop ? percent + " → " + stop.to + " %" : "~" + percent + " %"
                color: percent === null ? root.c.danger : Charge.low(percent, least) ? root.c.warning : root.c.dim
                font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
            }
            HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
            AppRightTap { id: menuTap; enabled: !!row.modelData && !root.still; onTapped: point => root.menuFor(row, point.position) }
            // The row being added is the one asked for already; ✕ is no click on its row, which stays when the removal is refused
            TapHandler { onTapped: point => { if (!(gone.visible && point.position.x >= gone.x) && (row.modelData || !root.adding)) root.route.choosePlace(row.last ? root.route.places.length - 1 : row.index) } }
            DragHandler {
                id: drag
                target: null
                enabled: root.route.stops.length > 0 && !root.still
                xAxis.enabled: false
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                cursorShape: Qt.ClosedHandCursor
                onActiveChanged: {
                    if (active) { root.lifted = row.index; root.target = row.index; return }
                    const from = root.lifted, to = root.target
                    root.lifted = -1; root.target = -1
                    // Later: the rows are made anew by it, this one too. The cursor of the keys stays where it was
                    if (from >= 0 && from !== to) Qt.callLater(root.dropped, from, to)
                }
                onActiveTranslationChanged: if (active) root.target = Math.max(0, Math.min(root.rows.length - 1, row.index + Math.round(activeTranslation.y / root.step)))
            }
            AppIconButton {
                id: gone
                visible: !!row.modelData && root.route.stops.length > 0 && !root.still && !root.c.pointerAway && over.hovered && root.lifted < 0
                anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                c: root.c; glyph: "x"; glyphSize: 14; tip: "Remove from route"; keys: "d"; tipAlign: "right"
                onClicked: root.removed(row.index)
            }
        }
    }
    function dropped(from, to) { route.move(from, to); route.spot = -1 }

    // A right click on a row: what its click, ✕ and d do. By the place too, as the rows may change under an open menu
    AppMenu {
        id: menu
        property int at: -1
        property var of: null
        visible: false          // not a row of the layout's; what shows is on the window while it is open
        c: root.c
        search: false; menuWidth: 230
        onPicked: item => {
            const now = root.route.places[at]
            if (root.still || !now || !of || !root.route.same(now, of)) return
            if (item.act === "remove") root.removed(at); else root.route.choosePlace(at)
        }
    }
    function menuFor(row, point) {
        menu.at = row.index; menu.of = row.modelData
        menu.openAt(row, point, [{ text: "Choose another place", glyph: "search", keys: "⏎", act: "choose" }]
            .concat(route.places.length > 2 ? [{ text: "Remove from route", glyph: "x", keys: "d", act: "remove" }] : []))
    }

    component More: Rectangle {
        id: more
        property string glyph: ""
        property string label: ""
        property string tip: ""
        property string keys: ""
        signal clicked()
        implicitWidth: words.x + words.implicitWidth + 10; implicitHeight: 30
        radius: 8
        color: near.hovered ? root.c.hover : "transparent"
        Text {
            id: plus
            x: 9; width: 20; anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: Icons.g(more.glyph); font.family: Icons.familyLight; font.pixelSize: 15; color: root.c.dim
        }
        Text {
            id: words
            anchors { left: plus.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
            textFormat: Text.PlainText
            text: more.label
            color: near.hovered ? root.c.text : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        HoverHandler { id: near; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: more.clicked() }
        Tip { x: plus.x; y: parent.height + 4; c: root.c; text: more.tip; keys: more.keys; hovered: near.hovered }
    }
    Row {
        visible: !root.still && !root.route.full
        spacing: 2
        More { glyph: "plus"; label: "Add stop"; tip: "Add a stop before the destination"; keys: "n"; onClicked: root.addAsked() }
        More { visible: root.route.returnable; glyph: "undo-2"; label: "Return to start"; tip: "Make the start the destination too"; onClicked: root.returnAsked() }
    }
}
