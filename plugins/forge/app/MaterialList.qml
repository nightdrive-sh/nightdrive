import QtQuick
import qs
import qs.kit

// What it is printed with: one row a material there is a profile for, its temperatures beside it. j k or a click pick.
Column {
    id: root
    required property QtObject c
    required property var store
    property string current: ""
    signal picked(string id)
    spacing: 2

    Repeater {
        model: root.store.materials
        AppRow {
            id: row
            required property var modelData
            c: root.c
            width: root.width
            implicitHeight: 38
            selected: modelData.id === root.current
            active: true
            TapHandler { onTapped: root.picked(row.modelData.id) }
            Text {
                id: name
                x: 14; anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.name
                font.family: root.c.font; font.pixelSize: Theme.size.text
                font.weight: row.selected ? Theme.weight.medium : Theme.weight.normal
                color: row.selected ? root.c.title : root.c.text
            }
            Text {
                anchors.left: name.right; anchors.leftMargin: 12
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                horizontalAlignment: Text.AlignRight; elide: Text.ElideRight
                text: row.modelData.nozzle + " °C, bed " + row.modelData.bed + " °C"
                font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.dim
            }
        }
    }
}
