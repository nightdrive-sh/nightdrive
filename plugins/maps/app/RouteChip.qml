import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// The route in a line over the map, while the sidebar with its steps is away (a narrow window, or hidden): how, how long and
// how far, and the buttons for a stop on the way under it. A click goes to the sidebar, with the steps open unless something is already.
AppFloatCard {
    id: root
    required property QtObject route
    property QtObject ideas: null       // SuggestStops
    readonly property bool suggests: !!ideas && !route.picking && !!route.way
    readonly property var way: route.way
    property real room: 400             // the width it may take
    signal opened()
    width: Math.max(row.width + 20, suggests ? Math.min(room, 270) : 0); height: 44 + (bar.item ? bar.height + 12 : 0)
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.opened(); onWheel: w => w.accepted = true }
    Loader {
        id: bar
        x: 12; y: 44; width: parent.width - 24
        active: root.suggests
        sourceComponent: SuggestBar { c: root.c; ideas: root.ideas }
    }
    Row {
        id: row
        x: 14; height: 44
        spacing: 10
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g(({ car: "car", bike: "bike", foot: "footprints" })[root.route.mode]); font.family: Icons.familyLight; font.pixelSize: 17
            color: root.c.accent
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, root.room - 97)     // the glyph, the button and the gaps
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: root.route.picking ? (root.route.picking === "stop" ? "Add a stop" : root.route.to ? "To " + root.route.to.name : root.route.from ? "From " + root.route.from.name : "New route")
                : root.way ? M.duration(root.way.seconds + (root.route.charge && root.route.charge.charging || 0)) + "  ·  " + M.distance(root.way.metres, Prefs.imperial)
                    + (root.route.charge ? "  ·  " + (root.route.charge.out === null ? "~" + root.route.charge.at[root.route.places.length - 1] + " %" : "no charge") : "")
                    + (root.route.stops.length ? "  ·  " + root.route.stops.length + (root.route.stops.length > 1 ? " stops" : " stop") : "") : root.route.trouble || "Finding a route…"
            color: root.route.trouble ? root.c.danger : root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipSide: "above"
            onClicked: root.route.picking ? root.route.cancel() : root.route.close()
        }
    }
}
