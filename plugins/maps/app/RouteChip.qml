import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The route in a line over the map, while the sidebar with its rows is away (a narrow window, or hidden): how, how long and
// how far, a red battery when the charge doesn't last it, and under it what can be put on it (AddStop) and the charging stops
// proposed. A click goes to the sidebar.
AppFloatCard {
    id: root
    required property QtObject route
    property QtObject ideas: null       // SuggestStops
    readonly property bool adds: !route.picking && !!route.way
    readonly property var way: route.way
    readonly property var charge: route.charge
    readonly property bool lacks: !!charge && !Charge.lasts(charge, Prefs.carLeastStop, Prefs.carLeastEnd)
    readonly property var plan: lacks && route.plan ? route.plan.found : null       // how long it takes with the stops proposed
    property real room: 400             // the width it may take
    signal opened()
    signal addAsked()
    signal returnAsked()
    signal chargingAsked()
    width: Math.max(row.width + 56, bar.item ? Math.min(room, bar.item.wants + 24) : 0); height: 44 + (bar.item ? bar.item.height + 12 : 0)
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.opened(); onWheel: w => w.accepted = true }
    Loader {
        id: bar
        x: 12; y: 44; width: root.width - 24
        active: root.adds
        sourceComponent: Column {
            readonly property real wants: buttons.width
            spacing: 6
            Row {
                id: buttons
                spacing: 6
                AddStop {
                    c: root.c; route: root.route; ideas: root.ideas
                    onAddAsked: root.addAsked()
                    onReturnAsked: root.returnAsked()
                }
                AppButton {
                    readonly property QtObject plan: root.route.plan
                    visible: !!plan && plan.found !== null
                    c: root.c; strong: true; tipAlign: "left"
                    glyph: visible && !plan.fresh ? "check" : "plus"
                    label: visible && !plan.fresh ? "Update charging" : visible && plan.stops.length === 1 ? "Add charging stop" : "Add charging stops"
                    tip: visible ? plan.stops.length + (plan.stops.length === 1 ? " stop, " : " stops, ") + M.duration(plan.found.charging) : ""; keys: "⇧N"
                    onClicked: root.chargingAsked()
                }
            }
            Text {                      // why no stop is suggested
                visible: text !== ""
                width: parent.width
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.ideas ? root.ideas.trouble : ""
                color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }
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
            width: Math.min(implicitWidth, root.room - 97 - (red.visible ? red.width + row.spacing : 0))     // the glyphs, the button and the gaps
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: root.route.picking ? (root.route.picking === "stop" ? "Add a stop" : root.route.to ? "To " + root.route.to.name : root.route.from ? "From " + root.route.from.name : "New route")
                : root.way ? M.duration(root.plan ? root.plan.seconds : root.way.seconds + (root.charge && root.charge.charging || 0)) + "  ·  " + M.distance(root.way.metres, Prefs.imperial)
                    + (root.charge && !root.lacks ? "  ·  ~" + root.charge.at[root.route.places.length - 1] + " %" : "")
                    + (root.route.stops.length ? "  ·  " + root.route.stops.length + (root.route.stops.length > 1 ? " stops" : " stop") : "") : root.route.trouble || "Finding a route…"
            color: root.route.trouble ? root.c.danger : root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
        }
        NeedsCharge {
            id: red
            visible: root.adds && root.lacks
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; out: root.charge ? root.charge.out : null
        }
    }
    AppIconButton {
        anchors { right: parent.right; rightMargin: 9 }
        y: 9
        c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipSide: "above"; tipAlign: "right"
        onClicked: root.route.picking ? root.route.cancel() : root.route.close()
    }
}
