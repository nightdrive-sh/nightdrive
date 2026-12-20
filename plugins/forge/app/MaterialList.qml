import QtQuick
import qs
import qs.kit

// What it is printed with: one row a material there is a profile for, its temperatures beside it, in the accent colour
// where they are the user's own (#5491). j k or a click pick; a right click (or a long press) opens
// its menu (MaterialMenu, #5526): its values as ⇧M opens them, Duplicate, and Rename and Delete for one of the user's.
// Forge's own come first, the user's after them, as `nightforge materials` lists them.
Column {
    id: root
    required property QtObject c
    required property var store
    property string current: ""
    signal picked(string id)
    signal menu(string id, Item row, point pos)     // pos in row's coordinates
    spacing: 2
    // A row's text starts this far inside its ground, and the page places the list as far out of its column on both
    // sides (ModelPage): the names line up with the heading Material, and the highlight reaches past them evenly
    readonly property int inset: 14
    component Value: Text {
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.c.dim
    }

    // The picked one's row, for its menu from a key (Menu, ⇧F10): the row's own corner
    function openMenu(id) {
        for (let i = 0; i < rows.count; i++) {
            const r = rows.itemAt(i)
            if (r && r.modelData.id === id) { root.menu(id, r, Qt.point(root.inset + 24, r.height)); return }
        }
    }

    Repeater {
        id: rows
        model: root.store.materials
        AppRow {
            id: row
            required property var modelData
            c: root.c
            width: root.width
            implicitHeight: 38
            selected: modelData.id === root.current
            active: true
            readonly property var changed: modelData.changed || []
            TapHandler { onTapped: root.picked(row.modelData.id); onLongPressed: root.menu(row.modelData.id, row, point.position) }
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: (p, b) => root.menu(row.modelData.id, row, p.position) }
            Text {
                id: name
                x: root.inset; anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.name
                font.family: root.c.font; font.pixelSize: Theme.size.text
                font.weight: row.selected ? Theme.weight.medium : Theme.weight.normal
                color: row.selected ? root.c.title : root.c.text
            }
            Row {
                anchors.right: parent.right; anchors.rightMargin: root.inset; anchors.verticalCenter: parent.verticalCenter
                Value { text: row.modelData.nozzle + " °C"; color: row.changed.indexOf("nozzle") >= 0 ? root.c.primary : root.c.dim }
                Value { text: ", bed " }
                Value { text: row.modelData.bed + " °C"; color: row.changed.indexOf("bed") >= 0 ? root.c.primary : root.c.dim }
                // Another of its values is the user's: said, not shown
                Value {
                    text: row.changed.some(k => k !== "nozzle" && k !== "bed") ? "  · yours" : ""
                    color: root.c.primary
                }
            }
        }
    }
}
