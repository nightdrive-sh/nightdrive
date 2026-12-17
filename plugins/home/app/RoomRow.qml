import QtQuick
import qs.kit

// A room in the sidebar: its icon, its name, how many of its lights are on. It drags to another place there (RoomDrop).
AppNavRow {
    id: row
    required property var room
    required property int on
    required property string tint       // its icon's colour, "" for none
    required property RoomDrop drop
    glyph: room.glyph || "house"
    // Picked or not, as Tasks' projects: it tells the groups apart at a glance
    glyphColor: tint || (selected ? c.accent : c.dim)
    label: room.name
    count: on ? String(on) : ""
    countColor: c.dim

    DragHandler {
        id: moving
        // A finger scrolls a sidebar that doesn't fit; a room is dragged with it only when all are in sight
        acceptedDevices: row.drop.sidebar.overflows ? PointerDevice.Mouse | PointerDevice.TouchPad : PointerDevice.AllDevices
        target: null                      // the row stays: RoomDrop draws what follows the pointer
        xAxis.enabled: false
        onCentroidChanged: if (active) row.drop.over(row.room, centroid.scenePosition)
        onActiveChanged: if (!active) Qt.callLater(row.drop.drop)
        // The drag taken away (another handler, the window gone) drops on nothing: told after it isn't active any more,
        // so the drop waits for it
        onCanceled: row.drop.leave()
    }
    // A row made anew while it was dragged: its last moves may have come after RoomDrop saw the rooms change
    Component.onDestruction: if (drop && drop.dragged === room.id) drop.leave()
}
