import QtQuick
import qs
import qs.kit
import "MapMath.js" as M

// A stop of a route opened on the map (#6060): its mark grown in its place into a card. What a charging stop's tells is ChargeTile, a
// suggested one's SuggestTile (#6062), a disturbance of the traffic's TrafficTile (#6064): each is this with its own rows.
AppFloatCard {
    id: root
    required property Item map
    property var now: null              // the stop open now, { lat, lng … }, null for none
    property bool hidden: false         // the search is over the map
    property string about: ""           // what the ⓘ tells, "": there is none
    property var stop: null             // as it was while the tile goes away
    readonly property bool shown: !!now && !hidden
    readonly property real wide: body.width
    default property alias rows: body.data
    property alias sign: sign.data      // the mark's own look, at the top
    signal closed()
    signal asked()                      // the ⓘ
    onNowChanged: if (now) stop = now
    Component.onCompleted: stop = now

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
        stop = now
        Qt.callLater(() => {
            const v = map.target || map.view
            if (!v || !root.shown) return
            const p = wanted(v), q = inside(p)
            if (Math.abs(p.x - q.x) > 1 || Math.abs(p.y - q.y) > 1) map.goTo(M.pan(v, p.x - q.x, p.y - q.y), 500)
        })
    }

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
        required property QtObject c
        width: parent ? parent.width : 0
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
    }
    component Name: Words { topPadding: 4; maximumLineCount: 2; elide: Text.ElideRight; color: c.title; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold }
    component Fact: Column {
        id: fact
        required property QtObject c
        property string title
        property string text
        property color tint: c.text
        Words { c: fact.c; text: fact.title; font.pixelSize: Theme.size.caption }
        Words { c: fact.c; text: fact.text; color: fact.tint; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold }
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
            Item {
                width: parent.width; height: 26
                Item { id: sign; width: parent.width; height: 24 }
                AppIconButton {
                    anchors { right: parent.right; rightMargin: -6 }
                    y: -2
                    c: root.c; glyph: "x"; tip: "Close"; keys: "Esc"; tipAlign: "right"
                    onClicked: root.closed()
                }
                AppIconButton {
                    anchors { right: parent.right; rightMargin: 24 }
                    y: -2
                    visible: root.about !== ""
                    c: root.c; glyph: "info"; tip: root.about; tipAlign: "right"
                    onClicked: root.asked()
                }
            }
        }
    }
}
