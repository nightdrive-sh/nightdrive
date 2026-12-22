import QtQuick
import QtQuick.Layouts
import qs.kit

// The folders and tags, left of the notes (#2016): All notes, then the folders as they are in ~/Notes (a subfolder under
// its parent, each with how many notes are in it and under it), then the #tags read from the notes' text. A click picks
// one and the list beside shows only its notes (Store.scope*). + by Folders makes one in the folder picked; an empty
// folder has a trash button under the pointer. A note dragged from the list is dropped on a folder here (NoteDrag.qml).
//
// From the keyboard (f, Tab, h or ← in the list: NoteKeys.qml): ↑ ↓ j k pick as they move, l → ⏎ h Esc or Tab go back to the
// notes, 1–9 pick the rows in order (from the list too), Delete takes an empty folder away. What isn't the sidebar's (? / n)
// is the window's (otherKey).
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false          // the keyboard is here: the picked row has the kit's frame
    property string dropPath: "\u0000"   // the folder under a note being dragged ("" the top), "\0" for none
    signal newFolder()
    signal removeFolder(string path)
    signal otherKey(var e)               // a key that isn't the sidebar's
    signal done()                        // back to the notes (the keyboard's)
    signal chosen()                      // a click picked a row: a narrow window shows the list again
    title: "Notes"
    // The logo as Tasks' (#3977): 19 px, in its place, the rows as there
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
    titleItems: AppIconButton {
        c: root.c; glyph: "folder-plus"; tip: "New folder"; keys: "⌘⇧N"; tipAlign: "right"
        onClicked: root.newFolder()
    }

    // Every row in order, for the keys: { kind: "all" | "folder" | "tag", key }
    readonly property var entries: [{ kind: "all", key: "" }]
        .concat(store.folders.map(f => ({ kind: "folder", key: f.path })))
        .concat(store.tags.map(t => ({ kind: "tag", key: t.name })))
    readonly property int current: store.scopeTag
        ? entries.findIndex(e => e.kind === "tag" && e.key.toLowerCase() === store.scopeTag.toLowerCase())
        : entries.findIndex(e => e.kind !== "tag" && e.key === store.scopeFolder)
    function pick(e) { if (e.kind === "tag") store.pickTag(e.key); else store.pickFolder(e.key) }
    function step(d) {
        const i = Math.max(0, Math.min(entries.length - 1, current + d))
        pick(entries[i])
    }
    NavKeys { id: navKeys }              // as in every app's sidebar (#5667)
    // 1–9 (#4130): All notes, then the folders, then the tags, as they are listed
    function pickAt(i) { if (i < entries.length) pick(entries[i]) }

    Keys.onPressed: e => {
        const k = e.key
        root.c.moved(e)                  // j k and the arrows show the keys' frame here too (AppPointer)
        const row = navKeys.row(e, current, entries.length)
        const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        const del = k === Qt.Key_Delete || !cmd && e.text === "d" || cmd && k === Qt.Key_Backspace
        if (row >= 0) { if (row !== current) pick(entries[row]) }
        else if (del && store.scopeFolder && !store.scopeTag) { if (!e.isAutoRepeat) root.removeFolder(store.scopeFolder) }
        // Back to the notes: l → as into them, h as Tasks' sidebar (#4129), f as it came
        else if (navKeys.leaves(e) || !cmd && e.text === "f") root.done()
        else return root.otherKey(e)
        e.accepted = true
    }

    // The folder (path) a note dragged to pos (in the window) would land in, "\0" for none: every folder row and
    // All notes, which is the top
    function dropAt(pos) {
        if (!overRows(pos)) return "\u0000"
        const rows = [allRow].concat(folderRows.rows())
        for (const r of rows) if (r.contains(r.mapFromItem(null, pos.x, pos.y))) return r.path
        return "\u0000"
    }

    AppNavRow {
        id: allRow
        readonly property string path: ""
        c: root.c
        glyph: "notebook-pen"; label: "All notes"
        count: root.store.notes.length || ""
        selected: root.current === 0
        active: root.active
        dropTarget: root.dropPath === ""
        onClicked: { root.store.pickFolder(""); root.chosen() }
    }

    AppNavSection { visible: root.store.folders.length > 0; c: root.c; text: "Folders" }
    Repeater {
        id: folderRows
        model: root.store.folders
        function rows() { const r = []; for (let i = 0; i < count; i++) if (itemAt(i)) r.push(itemAt(i)); return r }
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            readonly property string path: modelData.path
            Layout.leftMargin: inset + 14 * modelData.depth   // a subfolder under its parent
            c: root.c
            glyph: selected ? "folder-open" : "folder"
            label: modelData.name
            count: trashButton.visible ? "" : modelData.count || ""
            selected: root.current === 1 + index
            active: root.active
            dropTarget: root.dropPath === modelData.path
            onClicked: { root.store.pickFolder(modelData.path); root.chosen() }
            // An empty folder: under the pointer, its count gives way to taking it away
            AppIconButton {
                id: trashButton
                visible: row.hovered && row.modelData.count === 0
                anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                c: root.c; glyph: "trash-2"; hoverColor: root.c.sel
                tip: "Remove the empty folder"; keys: "d  Del"; tipSide: "right"
                onClicked: root.removeFolder(row.modelData.path)
            }
        }
    }

    AppNavSection { visible: root.store.tags.length > 0; c: root.c; text: "Tags" }
    Repeater {
        model: root.store.tags
        delegate: AppNavRow {
            required property var modelData
            required property int index
            c: root.c
            glyph: "hash"
            label: modelData.name
            count: modelData.count
            selected: root.current === 1 + root.store.folders.length + index
            active: root.active
            onClicked: { root.store.pickTag(modelData.name); root.chosen() }
        }
    }
    Item { Layout.fillHeight: true }
}
