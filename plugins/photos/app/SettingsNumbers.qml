import QtQuick

// SettingsNumbers side by side, equally wide and as high as the highest of them. tiles: SettingsNumber's, each with its page
Row {
    id: root
    required property QtObject c
    property var tiles: []
    signal picked(string page)
    width: parent ? parent.width : 0
    spacing: width < 400 ? 6 : 10
    readonly property real highest: { let h = 0; for (let i = 0; i < all.count; i++) { const n = all.itemAt(i); if (n) h = Math.max(h, n.implicitHeight) } return h }
    Repeater {
        id: all
        model: root.tiles
        SettingsNumber {
            required property var modelData
            c: root.c
            tile: modelData
            width: (root.width - (all.count - 1) * root.spacing) / Math.max(1, all.count)
            height: root.highest
            onClicked: root.picked(modelData.page)
        }
    }
}
