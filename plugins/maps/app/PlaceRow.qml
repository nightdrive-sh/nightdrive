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
        x: 10; anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: Icons.g(root.place.glyph || "map-pin"); font.family: Icons.familyLight; font.pixelSize: 17
        color: root.selected ? root.c.accent : root.c.dim
    }
    Column {
        anchors { left: icon.right; leftMargin: 12; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
        spacing: 1
        component Line: Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font }
        Line {
            text: root.place.name || ""
            color: root.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
        }
        Line {
            text: [root.place.kind, root.place.brief].filter(t => t).join(" · ")
            color: root.c.dim; font.pixelSize: Theme.size.small
        }
    }
}
