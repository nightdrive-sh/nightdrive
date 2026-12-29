import QtQuick
import "SettingsFrame.js" as Frame

// AppSettingsNumbers side by side, equally wide and as high as the highest of them. tiles: AppSettingsNumber's, each with its page. One stop
// for ↑ ↓ (AppSettings): ← → go from number to number and ⏎ opens the page
Row {
    id: root
    required property QtObject c
    property var tiles: []
    signal picked(string page)
    property bool current: false            // AppSettings', as AppSettingsStop's
    property var frame: null
    readonly property bool here: current && !!frame && !frame.aside
    readonly property bool settingsStop: visible && tiles.length > 0
    onSettingsStopChanged: { const f = Frame.of(parent); if (f) Qt.callLater(f.settle) }
    property int at: 0
    readonly property int on: Math.min(at, tiles.length - 1)       // there may be fewer of them now
    function act() { picked(tiles[on].page) }
    // From the first ← goes on to the sidebar
    function turn(by) { if (on + by < 0) return false; at = Math.min(tiles.length - 1, on + by); return true }
    width: parent ? parent.width : 0
    spacing: width < 400 ? 6 : 10
    readonly property real highest: { let h = 0; for (let i = 0; i < all.count; i++) { const n = all.itemAt(i); if (n) h = Math.max(h, n.implicitHeight) } return h }
    Repeater {
        id: all
        model: root.tiles
        AppSettingsNumber {
            required property var modelData
            required property int index
            current: root.here && index === root.on
            c: root.c
            tile: modelData
            width: (root.width - (all.count - 1) * root.spacing) / Math.max(1, all.count)
            height: root.highest
            onClicked: { root.at = index; root.picked(modelData.page) }
        }
    }
}
