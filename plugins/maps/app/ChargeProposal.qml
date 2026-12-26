import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// In a route's Charging (RouteFolds), when the car's charge doesn't last it: where to charge on the way (ChargePlan) and how long at
// each. A click on a charger opens its tile on the map (ChargeTile); Charging's own row tells how many there are and adds them all.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject plan
    property int at: -1                 // the row the keys are on
    property bool active: false
    signal shown(int index)
    spacing: 2

    component Words: Text {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
    }
    Words {
        visible: root.plan.trouble !== ""
        Layout.topMargin: 2; Layout.bottomMargin: 4
        text: root.plan.trouble
        color: root.c.warning
    }
    Repeater {
        model: root.plan.stops
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: "ev-charger"
            glyphColor: Charge.tint(modelData.state, root.c)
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
        Layout.topMargin: 2; Layout.bottomMargin: 6
        text: !root.plan.found ? "" : "About " + root.plan.found.end + " % on arrival. Times are estimates"
            + (root.plan.found.guessed ? "; your car's charging power isn't set, so it is guessed from the battery." : ".")
    }
}
