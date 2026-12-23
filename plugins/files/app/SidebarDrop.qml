import QtQuick
import Quickshell
import Quickshell.Io
import "Format.js" as Format
import "SidebarDrop.js" as Where

// What is dragged over Files' sidebar, and where it would land (SidebarDrop.js): files and folders from the list, another
// window or another app, and the sidebar's own rows (PlaceRow's ghost). One DropArea over it all, not one a row: the
// places between the rows and the free space under them count too, and only one of them can show at a time.
// - Files, or a folder on a row's middle: into that folder, as onto one in the list; on Trash, trashed. The row lights.
// - Folders between two rows or on the free space: kept in the sidebar (Finder's way), where the line or the Slot shows
//   it. They stay where they are on the disk.
DropArea {
    id: root
    required property var app
    required property QtObject c
    required property var rows            // () => SidebarDrop.js's rows as they are now
    property bool scrolls: false          // the sidebar doesn't fit and scrolls (PlaceRow)
    property real scrolledTo: 0           // the wheel moved the rows under a drag: where it would land is another place
    onScrolledToChanged: if (containsDrag) look()
    property var target: null             // SidebarDrop.js's at()
    readonly property bool own: app.placeDrag !== ""
    keys: ["text/uri-list", "files-place"]

    function into(entry) { return target !== null && target.kind === entry.kind && target.path === entry.path }

    // What is dragged: this window's own drag is known from its start, so the slot is open before the pointer comes;
    // another's once it is over the sidebar
    property var incoming: []
    readonly property var paths: own ? [app.placeDrag] : app.drag.paths.length ? app.drag.paths : incoming
    // Whether all of them are folders: a URL doesn't tell, so the disk is asked (a few ms); null until it answers
    property var folders: null
    onPathsChanged: {
        probe.running = false
        folders = own ? true : null
        // Thousands of paths pass ARG_MAX and the probe never starts (#4722): so many are no places to add anyway
        if (!own && paths.length > 500) folders = false
        else if (!own && paths.length) {
            probe.asked = paths
            // Through unwire.py: a folder named in Latin-1 keeps the byte Qt drops from argv (#4900)
            probe.command = ["python3", "-I", Quickshell.shellDir + "/kit/unwire.py"].concat(
                ["sh", "-c", 'for p; do [ -d "$p" ] || exit 1; done', "sh"].concat(paths).map(Format.wire))
            probe.running = true
        }
        look()
    }
    readonly property Process probe: Process {
        property var asked: []
        onExited: code => { if (asked === root.paths) { root.folders = code === 0; root.look() } }
    }

    // The slots: for an empty group as before, and under the bookmarks always while folders come. Once open one stays
    // until the drag ends, and it opens only when no row would move under the pointer by it
    property bool placesSlot: false
    property bool bookmarksSlot: false
    readonly property int slotHeight: 34
    function openSlots() {
        if (!paths.length || folders !== true) { placesSlot = bookmarksSlot = false; return }
        const none = g => !rows().some(r => Where.groupOf(r) === g)
        if (own) {
            placesSlot = placesSlot || none("places")
            bookmarksSlot = bookmarksSlot || none("bookmarks")
            return
        }
        if (!placesSlot && !containsDrag && none("places")) placesSlot = true
        if (bookmarksSlot) return
        const rs = rows(), kept = rs.filter(r => Where.groupOf(r))
        const top = kept.length ? kept[kept.length - 1].bottom : 0
        // 14: the gap over it when it is the group's first
        if (!containsDrag || Where.roomFor(drag.y, top, rs.length ? rs[rs.length - 1].bottom : 0, slotHeight + 14)) bookmarksSlot = true
    }

    function look() {
        openSlots()
        target = containsDrag && paths.length ? Where.at(drag.y, rows(), { folders: folders, own: own, paths: paths }) : null
        // Into a folder: Move or Copy beside the pointer; kept in the sidebar or on Trash, nothing
        if (containsDrag) app.dropLabel.over(root, drag.source, target && !target.group && target.kind !== "trash" ? target.path : "", drag.x, drag.y)
    }
    onEntered: e => {
        incoming = own || !e.hasUrls ? [] : local(e.urls)
        look()
    }
    onPositionChanged: look()
    onContainsDragChanged: if (!containsDrag) { incoming = []; look() }
    // Every URL's path, without a folder's last "/"; one that isn't a file's (an sftp:// folder) stays "", which is no folder
    function local(urls) { return urls.map(u => Format.path(u)).map(p => p.length > 1 ? p.replace(/\/+$/, "") : p) }

    // What the line or the row showed is what happens, so the target isn't looked for again
    onDropped: e => {
        const t = target, ps = paths, mine = own
        if (!t) { e.accepted = false; return }
        if (!t.group) { app.acts.dropped(e, t.path, t.kind === "trash"); return }
        if (mine) { app.acts.movePlace(ps[0], t.group, t.before); return }
        e.accept(Qt.CopyAction)
        app.acts.keepPlaces(ps, t.group, t.before)
    }

    // Between two rows: a line from a ring at its start, unlike the frame of a row that takes the folder in
    Item {
        visible: root.target !== null && root.target.group !== undefined && !root.target.slot
        x: root.c.compact ? 12 : 18; width: parent.width - 2 * x; height: 2
        y: visible ? root.target.line : 0
        Rectangle { x: 7; width: parent.width - 7; height: 2; radius: 1; color: root.c.accent }
        Rectangle {
            width: 8; height: 8; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: "transparent"; border.width: 2; border.color: root.c.accent
        }
    }
}
