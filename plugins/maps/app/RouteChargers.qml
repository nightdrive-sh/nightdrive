import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The charging points along the picked way, in driving order, in the sidebar while Chargers is open: how far on the way each is,
// its power, the free ones and the price. A click shows its card.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject chargers
    property int at: -1                 // the one whose card is open
    property bool active: false
    signal shown(int index)
    readonly property var list: chargers.beside ? chargers.beside.sites : []
    spacing: 2

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 8; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        readonly property string which: !root.chargers.beside ? "" : (root.chargers.beside.power ? root.chargers.beside.power + " kW or more" : "Any power")
            + (root.chargers.beside.connector ? ", " + root.chargers.plugWords[root.chargers.beside.connector] : "") + ", within " + M.distance(2000, Prefs.imperial)
        // Which part of it is in a country they aren't known in, "" none
        readonly property string outside: root.chargers.beside ? root.chargers.beside.outside : ""
        text: root.chargers.besideTrouble || (!root.chargers.beside ? "Finding charging points…" : root.list.length ? root.list.length + "  ·  " + which + " of the route" + (outside ? ". " + outside : "")
            : "No charging points along the route (" + which + "). " + (outside || "Only " + root.chargers.beside.country + (root.chargers.beside.country.includes(" and ") ? " are" : " is") + " covered."))
        color: root.chargers.besideTrouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Repeater {
        model: root.list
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
                text: [row.modelData.kw + " kW", Charge.free(row.modelData), row.modelData.price || "price unknown"].join(" · ")
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
        }
    }
}
