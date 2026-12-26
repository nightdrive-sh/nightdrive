import QtQuick
import QtQuick.Shapes
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// A route's charging stop opened on the map (#6060): its mark grown in its place into what one decides by, how it is there
// now, the charge on coming and leaving and the time it takes. Proposed, it can be accepted alone or changed to another (ChargeSwap);
// on the route already, changed or removed. All there is of the charger is in its card (PlaceCard), a click on the name away.
AppFloatCard {
    id: root
    required property QtObject stops    // ChargeStops
    required property Item map
    property var stop: null             // as it was while the tile goes away
    readonly property bool own: stops.place >= 0
    readonly property bool shown: !!stops.stop && !stops.hidden
    Connections { target: root.stops; function onStopChanged() { if (root.stops.stop) root.stop = root.stops.stop } }
    Component.onCompleted: stop = stops.stop

    // Inside the map's edges, clear of the search and the buttons at the right, and else with its first row where the mark is
    readonly property real side: 12
    readonly property real head: map.under
    readonly property real most: map.width - map.toolsRoom - side
    readonly property real foot: map.height - Math.max(map.creditRoom + 6, map.coverFoot ? map.coverFoot + 38 : 0)
    width: Math.min(300, most)
    height: Math.min(body.height + 26, Math.max(120, foot - head))
    function wanted(view) {
        const o = stop && view ? M.offset(view, stop.lng, stop.lat) : { x: 0, y: 0 }
        return { x: o.x + map.width / 2 - width / 2, y: o.y + map.height / 2 - 26 }
    }
    function inside(p) { return { x: Math.max(side, Math.min(side + most - width, p.x)), y: Math.max(head, Math.min(foot - height, p.y)) } }
    readonly property var mark: wanted(map.view)
    x: inside(mark).x; y: inside(mark).y
    // Opened: the map goes as much aside as the tile would have been over its edge
    function come() {
        stop = stops.stop
        Qt.callLater(() => {
            const v = map.target || map.view
            if (!v || !root.shown) return
            const p = wanted(v), q = inside(p)
            if (Math.abs(p.x - q.x) > 1 || Math.abs(p.y - q.y) > 1) map.goTo(M.pan(v, p.x - q.x, p.y - q.y), 500)
        })
    }
    function change() { swap.open(changer) }

    // From the mark's size and place, and back into it
    property real grown: shown ? 1 : 0
    Behavior on grown { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
    visible: grown > 0.01
    enabled: shown
    opacity: grown
    transform: Scale {
        origin.x: root.mark.x + root.width / 2 - root.x; origin.y: root.mark.y + 26 - root.y
        xScale: 0.35 + 0.65 * root.grown; yScale: 0.35 + 0.65 * root.grown
    }
    // Its clicks aren't the map's
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }

    component Words: Text {
        width: parent ? parent.width : 0
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
    }
    Flickable {
        id: flick
        anchors { fill: parent; topMargin: 13; bottomMargin: 13 }
        contentHeight: body.height
        clip: interactive
        interactive: contentHeight > height + 1
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: flick; enabled: flick.interactive }
        Column {
            id: body
            x: 16
            width: flick.width - 32
            spacing: 4
            readonly property var s: root.stop || ({ name: "", kw: 0, state: "unknown", free: 0, total: 0, operators: [], arrive: null, leave: 0, seconds: null })
            Item {
                width: parent.width; height: 26
                // The mark's own look (web/chargers.js)
                Rectangle {
                    width: sign.width + 18; height: 24; radius: 7
                    color: Charge.tint(body.s.state, root.c)
                    Row {
                        id: sign
                        anchors.centerIn: parent
                        spacing: 5
                        component Bit: Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; color: root.c.solid; font.pixelSize: Theme.size.body; font.family: root.c.font; font.weight: Theme.weight.bold; font.features: { "tnum": 1 } }
                        Shape {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 9; height: 10; preferredRendererType: Shape.CurveRenderer
                            ShapePath { strokeWidth: -1; fillColor: root.c.solid; PathSvg { path: "M6.4 0 1.4 5.8h3L3.6 10 8.6 4.2H5.4z" } }
                        }
                        Bit { text: body.s.kw + " kW" }
                        Bit { visible: !!body.s.total; text: (body.s.state === "unknown" ? "?" : body.s.free) + "/" + body.s.total; font.weight: Theme.weight.demibold }
                    }
                }
                AppIconButton {
                    anchors { right: parent.right; rightMargin: -6 }
                    y: -2
                    c: root.c; glyph: "x"; tip: "Close"; keys: "Esc"; tipAlign: "right"
                    onClicked: root.stops.close()
                }
                AppIconButton {
                    anchors { right: parent.right; rightMargin: 24 }
                    y: -2
                    c: root.c; glyph: "info"; tip: "Plugs, prices and opening hours"; tipAlign: "right"
                    onClicked: root.stops.chargers.pick({ lat: root.stop.lat, lng: root.stop.lng })
                }
            }
            Words {
                topPadding: 4
                text: body.s.name
                maximumLineCount: 2; elide: Text.ElideRight
                color: root.c.title; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
            }
            Words {
                visible: text !== ""
                text: (body.s.operators || []).filter(o => o !== body.s.name).join(", ")
                maximumLineCount: 1; elide: Text.ElideRight
            }
            Words {
                text: [Charge.said(body.s), body.s.price || ""].filter(t => t).join(" · ")
                color: Charge.tint(body.s.state, root.c)
            }
            Row {
                width: parent.width
                topPadding: 8; bottomPadding: 10
                component Fact: Column {
                    property string title
                    property string text
                    property color tint: root.c.text
                    width: body.width / 3
                    Words { text: parent.title; font.pixelSize: Theme.size.caption }
                    Words { text: parent.text; color: parent.tint; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold }
                }
                Fact { title: "On arrival"; text: body.s.arrive === null ? "–" : body.s.arrive + " %"; tint: body.s.arrive !== null && Charge.low(body.s.arrive, Prefs.carLeastStop) ? root.c.warning : root.c.text }
                Fact { title: "Leaving"; text: body.s.leave + " %" }
                Fact { title: "Charging"; text: body.s.seconds === null ? "–" : "~" + M.duration(body.s.seconds) }
            }
            Row {
                spacing: 8
                AppButton {
                    visible: !root.own
                    c: root.c; strong: true; glyph: "check"; label: "Accept"; cap: "n"
                    tip: "Add this stop to the route"; tipAlign: "left"
                    enabled: root.stops.ready; opacity: enabled ? 1 : 0.5
                    onClicked: root.stops.accept()
                }
                AppButton {
                    id: changer
                    c: root.c; glyph: root.stops.ready && !swap.busy ? "arrow-left-right" : "loader-circle"; busy: !root.stops.ready || swap.busy
                    label: "Change"; cap: "⇧X"
                    tip: "Choose another charger here"; tipAlign: "left"
                    enabled: root.stops.ready && !swap.busy
                    onClicked: root.change()
                }
                AppButton {
                    visible: root.own
                    c: root.c; glyph: "trash-2"; label: "Remove"; cap: "d"
                    tip: "Remove from the route"; tipAlign: "left"
                    onClicked: root.stops.remove()
                }
            }
        }
    }
    ChargeSwap { id: swap; c: root.c; stops: root.stops; map: root.map }
}
