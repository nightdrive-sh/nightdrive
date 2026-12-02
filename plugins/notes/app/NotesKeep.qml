import QtQuick
import Quickshell
import qs.kit

// Where Notes is, kept over Quickshell's reload on save (#4178, the kit's AppKeep): the note open, the folder or tag
// picked, the search with its words and cursor, the sidebars as shown, where the keys were (the text, the search, the
// folders or the list), the cursor and scroll in the note, and what was written in it and not yet saved. Without it
// a reload opened the newest note at its top, and the next keys went to the list. A Scope beside the window: a reload
// reaches a PersistentProperties there, not inside a window.
Scope {
    id: root
    required property var win            // shell.qml's window
    required property var store          // Store
    required property var view           // NoteView
    required property var list           // NoteList
    required property var nav            // NavSidebar
    required property var search         // NoteSearch

    readonly property var ed: view.noteEditor.markdown     // the kit's MarkdownEditor
    property var kept: null

    AppKeep {
        id: keep
        name: "notes"
        wait: true
        state: {
            const e = root.ed
            return {
                picked: root.store.picked, folder: root.store.scopeFolder, tag: root.store.scopeTag,
                query: root.list.field.text, queryCursor: root.list.field.cursorPosition,
                sidebar: root.win.sidebarChoice, nav: root.win.navChoice, listOpen: root.win.listOpen, navOpen: root.win.navOpen,
                keys: e.typing ? "text" : root.list.field.focus ? "search" : root.nav.focus ? "nav" : "",
                note: e.open ? e.fileId : "", cursor: e.open ? e.cursor : 0, y: e.open ? e.scrollY : 0,
                // What isn't saved yet: the text and the file's as it was read
                text: e.open && e.dirty ? e.text : null, base: e.open && e.dirty ? e.base : ""
            }
        }
        onLoaded: k => {
            if (!k || !k.picked) { done(); return }
            root.kept = k
            // Before the first list: it keeps a note picked that is there, else picks the first
            root.store.scopeFolder = k.folder || ""
            root.store.scopeTag = k.tag || ""
            root.store.picked = k.picked
            root.win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            root.win.navChoice = k.nav === undefined ? null : k.nav
            root.win.listOpen = !!k.listOpen
            root.win.navOpen = !!k.navOpen
            if (k.query) { root.list.field.text = k.query; root.search.query = k.query }
        }
    }

    // The note is in the editor once its file has been read (NoteView.sync): the text, cursor and keys go back then
    Connections {
        target: root.ed
        enabled: root.kept !== null && !keep.live
        // After load() has set the text: it names the file first, then resets the text and its cursor
        function onFileIdChanged() { Qt.callLater(root.resume) }
    }
    function resume() {
        const k = kept
        if (!ed.open || ed.fileId !== k.picked) return
        if (k.note === k.picked) {
            // Unsaved then, unless its save came in meanwhile (the file has it now)
            if (typeof k.text === "string" && k.text !== store.text) ed.resume(k.note, k.text, k.base, k.cursor, false)
            else ed.moveTo(k.cursor)
            // Enter's own placing (the end of the note, the first time) would move the cursor kept
            view.noteEditor.placed = true
        }
        Qt.callLater(() => {
            if (k.note === k.picked && k.y > 0) ed.scroll(k.y - ed.scrollY)
            if (k.keys === "text") ed.focusText()
            else if (k.keys === "search") { list.field.forceActiveFocus(); list.field.cursorPosition = Math.min(k.queryCursor || 0, list.field.text.length) }
            else if (k.keys === "nav") nav.forceActiveFocus()
            keep.done()
        })
    }
    // The note gone meanwhile, or no list: kept as it is, a moment after
    Timer { interval: 4000; running: root.kept !== null && !keep.live; onTriggered: keep.done() }
}
