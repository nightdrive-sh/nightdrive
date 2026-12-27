import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// Under the way of a route with stops (#6082): the others there were to pick from, folded to a row. Each tells how much longer it takes than
// the one picked, as neither has the stops in it. One clicked takes its place (RoutePick.take).
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    required property QtObject rows     // RouteRows
    property bool active: false
    readonly property QtObject pick: route.picked
    signal shown(string kind, int index)
    signal turned(string which)
    spacing: 2

    function under(kind) { return rows.row.kind === kind ? rows.row.i : -1 }
    RouteFold {
        c: root.c
        glyph: "split"; name: "Other ways"; tip: "other ways"
        open: root.pick.open
        value: root.pick.others.length ? open ? "without stops" : String(root.pick.others.length) : ""
        selected: root.active && root.under("fold") === "ways"
        active: root.active
        onTurned: root.turned("ways")
    }
    Repeater {
        model: root.pick.shown ? root.pick.others : []
        delegate: RouteWay {
            required property int index
            required property var modelData
            c: root.c; route: root.route; at: -1
            way: modelData.way
            time: Math.abs(modelData.more) < 30 ? "Same time" : (modelData.more > 0 ? "+" : "−") + M.duration(Math.abs(modelData.more))
            selected: root.active && root.under("other") === index
            active: root.active
            onClicked: root.shown("other", index)
        }
    }
    Text {
        visible: root.pick.shown && !root.pick.others.length
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 4; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.pick.trouble || "Finding other ways…"
        color: root.pick.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
    }
}
