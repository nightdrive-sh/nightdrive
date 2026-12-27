import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// One of the ways found, a line: how long, how far and by what road, and a red battery when the car's charge doesn't last it. Only the
// picked one tells more: how long it takes with the charging stops proposed (#6075).
AppNavRow {
    id: root
    required property QtObject route
    required property int at
    property var way: route.routes[at] || null       // RouteOthers gives one that isn't among them, `at` -1, with its own time
    readonly property bool taken: route.index === at
    readonly property var charge: route.charges[at] || null
    readonly property bool lacks: charge !== null && !Charge.lasts(charge, Prefs.carLeastStop, Prefs.carLeastEnd)
    readonly property var plan: taken && lacks && route.plan ? route.plan.found : null
    property string time: way ? M.duration(way.seconds + (!plan && charge && charge.charging || 0)) : ""
    readonly property string more: plan && plan.charging > 0 ? M.duration(plan.seconds) + " with charging" : ""
    implicitHeight: more ? 56 : 38
    glyphColor: "transparent"           // it has none: how it is gone shows over them
    // The picked way keeps its ground while the keys pass over the others, which have only the frame
    color: taken ? c.sel : hovered || selected ? c.hover : "transparent"
    component Line: Text { textFormat: Text.PlainText; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim; font.features: { "tnum": 1 } }
    Line {
        id: long
        x: 12; y: 9
        text: root.time
        color: root.taken ? root.c.title : root.c.text; font.pixelSize: Theme.size.text; font.weight: root.taken ? Theme.weight.demibold : Theme.weight.normal
    }
    Line {
        id: far
        readonly property string via: !root.way || !root.way.via ? "" : /^E?\s?\d/.test(root.way.via) ? "via " + root.way.via : root.way.via        // a road's name needs no word before it
        anchors { left: long.right; leftMargin: 10; baseline: long.baseline }
        width: Math.min(implicitWidth, red.x - 6 - (also.text ? also.implicitWidth : 0) - x)
        elide: Text.ElideRight
        text: root.way ? [M.distance(root.way.metres, Prefs.imperial), via].filter(t => t).join(" · ") : ""
        HoverHandler { id: over }
        Tip { y: parent.height + 8; c: root.c; text: far.truncated ? far.via : ""; hovered: over.hovered }
    }
    Line {
        id: also
        anchors { left: far.right; baseline: long.baseline }
        text: !root.way ? "" : (root.way.toll ? " · toll" : "") + (root.way.ferry ? " · ferry" : "")
    }
    NeedsCharge {
        id: red
        x: root.width - (visible ? width + 10 : 10); anchors.verticalCenter: long.verticalCenter
        visible: root.lacks
        c: root.c; out: root.charge ? root.charge.out : null
    }
    Line { visible: root.more !== ""; x: 12; y: 31; text: root.more; color: root.c.text }
}
