import QtQuick

// A quick task's icon, in the bottom bar and on its card: the Lucide one of what it came from (#4518), else its app's;
// with neither, a step's checklist or another's bell
Item {
    id: i
    required property var row              // quick.json's
    property int size: 16
    property color color: Theme.dim        // the glyph's; an app's icon has its own
    readonly property string app: row.app ? (row.app.icon || row.app.entry || "") : ""
    readonly property string glyph: Icons.map[row.icon] !== undefined ? row.icon : ""
    width: size; height: size
    AppIcon {
        id: img
        anchors.fill: parent
        sourceSize.width: 2 * i.size; sourceSize.height: 2 * i.size
        name: i.glyph ? "" : i.app
        visible: status === Image.Ready
    }
    Text {
        visible: !img.visible
        anchors.centerIn: parent
        text: Icons.g(i.glyph || (i.row.kind === "step" ? "list-checks" : "bell"))
        color: i.color
        font { family: Icons.family; pixelSize: i.size }
    }
}
