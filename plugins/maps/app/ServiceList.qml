import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// The services found, nearest first, in the sidebar in Favourites' place: how far each is, and whether it is open. A click
// shows its card.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject services
    property bool active: false
    signal shown(int index)
    spacing: 2

    AppNavSection { c: root.c; text: root.services.kind ? root.services.kind.label : "" }
    Text {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        readonly property int count: root.services.places.length
        text: root.services.trouble || (root.services.busy ? "Searching…"
            : !root.services.found ? "The area is too large. Zoom in to search."
            : !count ? (root.services.openOnly && root.services.found.length ? "All of them are closed now." : "None here. Move the map or zoom out, and search again.")
            : !root.services.list.length ? "The nearest " + root.services.listed + " are closed now. The map has " + count + " more, whose hours weren't looked up."
            : (count > root.services.list.length ? "The nearest " + root.services.list.length + " of " + count : count + " found") + ", by distance from " + (root.services.fromHere ? "you" : "the map's middle"))
        color: root.services.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Text {
        visible: root.services.moreTrouble !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.bottomMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: "Opening hours didn't load. " + root.services.moreTrouble
        color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Repeater {
        model: root.services.list
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph
            glyphMiddle: name.y + name.height / 2
            implicitHeight: 48
            selected: root.services.index === index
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
                // One without a name of its own is told apart by its street
                text: row.modelData.name + (row.modelData.name === row.modelData.kind && row.modelData.street ? ", " + row.modelData.street : "")
                color: row.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            }
            Line {
                x: 40; y: 26
                width: parent.width - 50
                text: root.services.words(row.modelData)
                color: row.modelData.open === true ? root.c.ok : row.modelData.open === false ? root.c.warning : root.c.dim; font.pixelSize: Theme.size.small
            }
        }
    }
}
