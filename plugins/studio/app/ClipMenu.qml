import QtQuick
import qs
import qs.kit
import "clips.js" as Clips

// An audio clip's menu: a right click on it on the lane (AudioLane.qml). Its level first (#5319: Normalize to −1 dBFS,
// back to 0 dB), then cutting it and what takes it away, as TrackMenu's order. Each row does what its key or handle
// does; the lane does the work, each one undo step.
Item {
    id: cm
    required property QtObject c
    required property Item lane

    property var clip: null                 // which clip, by its place (AudioLane.clipKey), not its index

    // At the pointer: pos in item's coordinates, as TrackMenu's
    function openAt(item, pos, i) {
        const cl = lane.clips[i]
        if (!cl) return
        clip = lane.clipKey(cl)
        spot.parent = item
        spot.x = pos.x - 24
        spot.y = pos.y
        const db = Clips.gainOf(cl)
        const rows = [
            { id: "normalize", text: "Normalize", glyph: "maximize-2", detail: Clips.gainText(Clips.NORMALIZE_DB) + " peak" },
            { id: "reset", text: "Gain to 0 dB", glyph: "rotate-ccw", detail: db === 0 ? "" : Clips.gainText(db) },
            { id: "split", text: "Split at Marker", glyph: "scissors", keys: "b", line: true },
            { id: "delete", text: "Delete", glyph: "trash-2", keys: "⌫", line: true },
        ]
        menu.open(spot, rows)
    }

    function act(id) {
        // Found again: the clips may have changed while the menu was open (a take landing)
        const i = lane.indexOf(clip)
        if (i < 0) return
        if (id === "normalize") lane.normalize(i)
        else if (id === "reset") lane.setGain(i, 0)
        else if (id === "split") lane.splitMarker(i)
        else if (id === "delete") { lane.sel = i; lane.deleteSelected() }
    }

    function close() { menu.close() }

    Item { id: spot; width: 1; height: 0 }

    AppMenu {
        id: menu
        c: cm.c
        search: false
        menuWidth: 260
        rowHeight: 38                   // Studio's menus at the kit's larger sizes (TrackMenu)
        textSize: Theme.size.lead
        onPicked: item => cm.act(item.id)
    }
}
