import QtQuick
import qs
import qs.kit

// A track's menu: a right click on it in the sidebar (TrackList.qml). Ordered as every app's menu (kit/README.md ›
// menus): what is done most (mute, solo), then renaming and arranging, last what takes it away. Rows keep their
// places as a state changes: the word changes (Mute, Unmute). Each row does what its key does in Studio.qml.
Item {
    id: tm
    required property QtObject c
    required property QtObject song
    signal renameAsked(int i)
    signal hideAsked(int i)

    property int track: -1

    // At the pointer: pos in item's coordinates. The menu shows 24 px right of its anchor (AppMenu.place), so a spot of
    // no height that far left of the pointer puts its corner there.
    function openAt(item, pos, i) {
        const t = song.project ? song.project.tracks[i] : null
        if (!t) return
        track = i
        spot.parent = item
        spot.x = pos.x - 24
        spot.y = pos.y
        const n = song.project.tracks.length
        const rows = [
            { id: "mute", text: t.mute ? "Unmute" : "Mute", glyph: t.mute ? "volume-2" : "volume-x", keys: "m" },
            { id: "solo", text: t.solo ? "Unsolo" : "Solo", glyph: "headphones", keys: "s" },
            // Out of the faint notes behind the other tracks' (#5348)
            { id: "hide", text: t.hidden ? "Show in Background" : "Hide from Background", glyph: t.hidden ? "eye" : "eye-off", keys: "h" },
            { id: "rename", text: "Rename", glyph: "pencil", line: true },
            { id: "duplicate", text: "Duplicate", glyph: "copy", keys: "⌘D" },
        ]
        if (i > 0) rows.push({ id: "up", text: "Move Up", glyph: "arrow-up" })
        if (i < n - 1) rows.push({ id: "down", text: "Move Down", glyph: "arrow-down" })
        // The last track stays: a song always has one (Song.removeTrack)
        if (n > 1) rows.push({ id: "delete", text: "Delete", glyph: "trash-2", keys: "⌘⌫", line: true })
        menu.open(spot, rows)
    }

    function act(id) {
        const i = track, t = song.project.tracks[i]
        if (id === "mute") song.setTrack(i, { mute: !t.mute })
        else if (id === "solo") song.setTrack(i, { solo: !t.solo })
        else if (id === "hide") hideAsked(i)
        else if (id === "rename") renameAsked(i)
        else if (id === "duplicate") song.duplicateTrack(i)
        else if (id === "up") song.moveTrack(i, -1)
        else if (id === "down") song.moveTrack(i, 1)
        else if (id === "delete") song.removeTrack(i)
    }

    Item { id: spot; width: 1; height: 0 }

    AppMenu {
        id: menu
        c: tm.c
        search: false
        menuWidth: 240
        rowHeight: 38                   // Studio's menus at the kit's larger sizes, as its panels (#5316)
        textSize: Theme.size.lead
        onPicked: item => tm.act(item.id)       // the keys go back where they were by themselves (AppMenu.close)
    }
}
