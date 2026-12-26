import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// Under a route's ways in the sidebar, when the car's charge doesn't last it: where to charge on the way (ChargePlan), how long at
// each and the trip with it. A click on a charger shows its card, the button adds them all to the route.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject plan
    property int at: -1                 // the row the keys are on
    property bool active: false
    signal shown(int index)
    signal added()
    spacing: 2

    component Words: Text {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
    }
    Words {
        readonly property int many: root.plan.stops.length
        Layout.topMargin: 8; Layout.bottomMargin: 2
        text: root.plan.trouble ? "No charging stops to propose. " + root.plan.trouble : !root.plan.found ? "Finding charging stops…"
            : !many ? "No need to charge on the way"
            : "Needs charging: " + many + (many === 1 ? " stop" : " stops") + ", " + M.duration(root.plan.found.charging)
        color: root.plan.trouble ? root.c.warning : root.plan.found ? root.c.title : root.c.dim
        font.pixelSize: root.plan.found ? Theme.size.body : Theme.size.small
        font.weight: root.plan.found ? Theme.weight.demibold : Theme.weight.normal
    }
    Repeater {
        model: root.plan.stops
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: "ev-charger"
            glyphColor: modelData.state === "free" ? root.c.ok : modelData.state === "none" ? root.c.warning : root.c.dim
            glyphMiddle: name.y + name.height / 2
            implicitHeight: 48
            selected: root.at === index
            active: root.active
            onClicked: root.shown(index)
            component Line: Text { elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font; font.features: { "tnum": 1 } }
            Line {
                id: far
                anchors { right: parent.right; rightMargin: 10 }
                y: 8
                text: M.distance(row.modelData.metres, Prefs.imperial)
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
            Line {
                id: name
                x: 40; y: 6
                width: far.x - 48
                text: row.modelData.name
                color: row.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            }
            Line {
                x: 40; y: 26
                width: parent.width - 50
                text: row.modelData.kw + " kW · " + row.modelData.arrive + " → " + row.modelData.leave + " % · " + M.duration(row.modelData.seconds)
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
        }
    }
    Words {
        visible: root.plan.found !== null
        Layout.topMargin: 2
        text: !root.plan.found ? "" : M.duration(root.plan.found.seconds) + " in all, about " + root.plan.found.end + " % on arrival. Times are estimates"
            + (root.plan.found.guessed ? "; your car's charging power isn't set, so it is guessed from the battery." : ".")
    }
    AppButton {
        visible: root.plan.found !== null
        Layout.leftMargin: root.c.inset + 12; Layout.topMargin: 6; Layout.bottomMargin: 6
        c: root.c; strong: true
        glyph: root.plan.fresh ? "plus" : "check"; cap: "⇧N"
        label: !root.plan.fresh ? "Update charging" : root.plan.stops.length === 1 ? "Add stop" : "Add stops"
        onClicked: root.added()
    }
}
