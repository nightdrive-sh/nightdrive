import QtQuick
import QtQuick.Layouts
import qs.kit

// The folders and tags, left of the notes (#2016): All notes, then the folders as they are in ~/Notes (a subfolder under
// its parent, each with how many notes are in it and under it), then the #tags read from the notes' text. A click picks
// one and the list beside shows only its notes (Store.scope*). + by Folders makes one in the folder picked; an empty
// folder has a trash button under the pointer. One Claude uses without asking has a mark, and a right click gives or takes
// that (FolderMenu.qml). A note dragged from the list is dropped on a folder here (NoteDrag.qml).
//
// Its keys are NoteKeys.qml's: ↑ ↓ j k pick as they move, l → ⏎ h Esc or Tab go back to the notes, d takes an empty folder away.
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false          // the keyboard is here: the picked row has the kit's frame
    property string dropPath: "\u0000"   // the folder under a note being dragged ("" the top), "\0" for none
    property var claude: null            // ClaudeFolders; null where there is no Claude
    signal folderMenu(Item row, point at, string path)
    signal newFolder()
    signal removeFolder(string path)
    signal chosen()                      // a click picked a row: a narrow window shows the list again
    title: "Notes"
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
            readonly property bool free: !!root.claude && root.claude.paths.indexOf(modelData.path) >= 0
            labelInset: free ? mark.width + 6 : 0
            countInset: trashButton.visible ? trashButton.width : 0     // the name and its mark end before the button
            selected: root.current === 1 + index
            active: root.active
            dropTarget: root.dropPath === modelData.path
            AppRightTap { enabled: !!root.claude; onTapped: point => root.folderMenu(row, point.position, row.modelData.path) }
            // Claude uses it without asking: right after the name, so the counts keep their one edge (#6078)
            Text {
                id: mark
                visible: row.free
                x: Math.round(row.labelEnd) + 6; anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("bot"); color: markHover.hovered ? root.c.accent : row.countColor     // as dim as the count, a side note to the name
                font { family: Icons.familyLight; pixelSize: 12 }
                HoverHandler { id: markHover }
                Tip { c: root.c; x: parent.width + 8; y: (parent.height - height) / 2; text: "Claude uses it without asking"; hovered: markHover.hovered }
            }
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
