import QtQuick
import qs
import qs.kit

// A setting on its page, under its section's name when it is the section's first; among the search's hits, with its page at
// the right. The arrow says it opens elsewhere: the launcher, or an app's own settings.
Item {
    id: root
    required property QtObject c
    required property var row
    property string heading: ""
    property bool first: false          // the page's first: no room over its heading
    property bool selected: false
    property bool active: false
    signal clicked()
    readonly property bool hit: row.where !== undefined
    implicitHeight: ground.y + ground.height

    Text {
        id: head
        visible: root.heading !== ""
        textFormat: Text.PlainText
        x: root.c.rowPad; y: root.first ? 0 : 18
        text: root.heading
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
    }
    AppRow {
        id: ground
        c: root.c
        y: head.visible ? head.y + head.height + 6 : 0
        width: root.width
        height: 40
        selected: root.selected
        active: root.active
        TapHandler { onTapped: root.clicked() }
        Text {
            id: glyph
            textFormat: Text.PlainText
            x: root.c.rowPad; anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.row.glyph); font.family: Icons.familyLight; font.pixelSize: 17
            color: root.selected ? root.c.accent : root.c.dim
        }
        Text {
            textFormat: Text.PlainText
            anchors { left: glyph.right; leftMargin: 14; right: end.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: root.row.name
            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.text
        }
        Text {
            id: end
            textFormat: Text.PlainText
            anchors { right: parent.right; rightMargin: root.c.rowPad; verticalCenter: parent.verticalCenter }
            width: Math.min(implicitWidth, ground.width * 0.45)
            elide: Text.ElideRight
            text: root.hit ? root.row.where : Icons.g("arrow-up-right")
            color: root.c.faint
            font.family: root.hit ? root.c.font : Icons.familyLight; font.pixelSize: root.hit ? Theme.size.small : 15
        }
    }
}
