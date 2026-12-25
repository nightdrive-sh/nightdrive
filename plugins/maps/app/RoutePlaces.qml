import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Stops.js" as Stops

// A route's places in the sidebar: where from, the stops, where to, each with the letter it has on the map. A click picks
// another in its place; a drag, or ⌥ ↑ ↓, moves it; a stop, or an end while there are stops, goes with its ✕ or d.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property int index: -1              // the row the keys are on
    property bool active: false
    signal removed(int index)
    signal addAsked()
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
                anchors { left: badge.right; leftMargin: 10; right: parent.right; rightMargin: gone.visible ? 34 : 10; verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: row.modelData ? row.modelData.name : row.picked ? "Search or click the map" : row.first ? "Choose a start" : "Choose a destination"
                color: row.modelData ? root.c.text : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
            }
            HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
            // The row being added is the one asked for already
            TapHandler { onTapped: if (row.modelData || !root.adding) root.route.choosePlace(row.last ? root.route.places.length - 1 : row.index) }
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

    Rectangle {
        visible: !root.still && !root.route.full
        Layout.fillWidth: true
        implicitHeight: 30
        radius: 8
        color: near.hovered ? root.c.hover : "transparent"
        Text {
            id: plus
            x: 9; width: 20; anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: Icons.g("plus"); font.family: Icons.familyLight; font.pixelSize: 15; color: root.c.dim
        }
        Text {
            anchors { left: plus.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
            textFormat: Text.PlainText
            text: "Add stop"
            color: near.hovered ? root.c.text : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        HoverHandler { id: near; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.addAsked() }
        Tip { x: plus.x; y: parent.height + 4; c: root.c; text: "Add a stop before the destination"; keys: "n"; hovered: near.hovered }
    }
}
