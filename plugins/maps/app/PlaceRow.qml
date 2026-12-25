import QtQuick
import qs
import qs.kit

// A found place in the search's list: its icon, its name, and under it what and where it is
AppRow {
    id: root
    property var place: ({})
    signal clicked()
    implicitHeight: 48
    apart: true
    TapHandler { onTapped: root.clicked() }
    Text {
        id: icon
        x: 10; y: Math.round(lines.y + name.height / 2 - height / 2)     // on the name's line, as AppNavRow's glyphMiddle
        textFormat: Text.PlainText
        text: Icons.g(root.place.glyph || "map-pin"); font.family: Icons.familyLight; font.pixelSize: 17
        color: root.selected ? root.c.accent : root.c.dim
    }
    Column {
        id: lines
        anchors { left: icon.right; leftMargin: 12; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
        spacing: 1
        component Line: Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font }
        Line {
            id: name
            text: root.place.name || ""
            color: root.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        }
        Line {
            text: [root.place.kind, root.place.brief].filter(t => t).join(" · ")
            color: root.c.dim; font.pixelSize: Theme.size.small
        }
    }
}
