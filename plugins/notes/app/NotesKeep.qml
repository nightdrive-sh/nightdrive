import QtQuick
import Quickshell
import qs.kit

// Where Notes is, kept over a restart, an update and a crash (the kit's AppPlace, #5905): the note open, the folder or
// tag picked, the search with its words and cursor, the sidebars as shown, where the keys were (the text, the search,
// the folders or the list), the cursor and scroll in the note, and the list's scroll. After the user closed the window
// only the folder or tag stays, its newest note shown.
// Over Quickshell's reload on save (#4178) also what isn't done yet: the texts not known to be saved, in whichever
// note, the files to name after their titles, and that the window was closing (#5083). A Scope beside the window: a
// reload reaches a PersistentProperties there, not inside a window.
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
    readonly property bool live: place.live                // all is back: the window may quit (shell.qml)

    // Closing saves the note, and may give its file another name or throw an empty new one away: the place is the one
    // from before that (last), written once all is done (end). own: the user's close, not a restart; the first one holds
    property var last: null
    property string how: ""
    function going(own) {
        if (how) return
        how = own ? "close" : "leave"
        const s = place.live ? place.state : kept
        // The empty new note goes: the one shown before it
        last = place.live && view.noteEditor.blankNew ? Object.assign({}, s, { picked: store.before, note: "" }) : s
    }
    function renamed(was, now) {
        if (last && last.picked === was) last = Object.assign({}, last, { picked: now, note: last.note === was ? now : last.note })
    }
    function end() { if (how === "close") place.close(); else place.leave() }

    KeepScroll {
        id: listScroll
        view: root.list.view
        ids: root.store.shown.map(n => n.id)
        of: root.store.scopeFolder + "#" + root.store.scopeTag + " " + root.list.field.text
    }

    AppPlace {
        id: place
        name: "notes"
        wait: true
        rest: ({ folder: root.last ? root.last.folder : root.store.scopeFolder, tag: root.last ? root.last.tag : root.store.scopeTag })
        state: {
            if (root.last) return root.last
            const e = root.ed
            return {
                picked: root.store.picked, folder: root.store.scopeFolder, tag: root.store.scopeTag,
                query: root.list.field.text, queryCursor: root.list.field.cursorPosition,
                sidebar: root.win.sidebarChoice, nav: root.win.navChoice, listOpen: root.win.listOpen, navOpen: root.win.navOpen,
                claude: root.win.claudeShown,
                keys: e.typing ? "text" : root.list.field.focus ? "search" : root.nav.focus ? "nav" : "",
                note: e.open ? e.fileId : "", cursor: e.open ? e.cursor : 0, y: e.open ? e.scrollY : 0,
                list: listScroll.place
            }
        }
        more: {
            const e = root.ed
            return {
                writing: root.view.noteEditor.writing,         // a new note left empty goes, one written in is refiled
                unsaved: e.unsaved, refiles: root.win.refiles, closing: root.how, last: root.last
            }
        }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            // Closed already: only what it waited for is left to do
            if (k.closing) { root.how = k.closing; root.last = k.last || k; root.win.quitting = true }
            else if (root.win.quitting) { root.last = k; root.closing() }
            if (k.closing) { root.putBack(); root.finish(); return }
            if (!k.picked) {
                root.store.scopeFolder = k.folder || ""
                root.store.scopeTag = k.tag || ""
                root.putBack(); root.finish(); return
            }
            // Before the first list: it keeps a note picked that is there, else picks the first
            root.store.scopeFolder = k.folder || ""
            root.store.scopeTag = k.tag || ""
            root.store.picked = k.picked
            root.win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            root.win.navChoice = k.nav === undefined ? null : k.nav
            root.win.listOpen = !!k.listOpen
            root.win.navOpen = !!k.navOpen
            root.win.claudeShown = !!k.claude
            if (k.query) { root.list.field.text = k.query; root.search.query = k.query }
            listScroll.resume(k.list)
        }
    }

    // The note is in the editor once its file has been read (NoteView.sync): the text, cursor and keys go back then
    Connections {
        target: root.ed
        enabled: root.kept !== null && !place.live
        // After load() has set the text: it names the file first, then resets the text and its cursor
        function onFileIdChanged() { Qt.callLater(root.resume) }
    }
    // The note gone meanwhile, or another one asked for (`notes show`): that one shows, or the first of the folder's
    Connections {
        target: root.store
        enabled: root.kept !== null && !place.live
        function onPickedChanged() { Qt.callLater(root.elsewhere) }
        function onLoadedChanged() { Qt.callLater(root.elsewhere) }
    }
    function elsewhere() {
        if (place.live || !store.loaded || store.note && store.picked === kept.picked) return
        drop()
    }
    // Something else asked for before it was back (`notes show`, `new`, `find`): that is where the user is
    function drop() {
        if (place.live || !kept || win.quitting) return
        listScroll.held = null
        list.view.positionViewAtIndex(store.index, ListView.Contain)
        putBack()
        finish()
    }
    function resume() {
        const k = kept
        if (place.live || !ed.open || ed.fileId !== k.picked) return
        putBack()
        if (k.note === k.picked) {
            // Its save is asked for again: load() goes on from that text, saved or a conflict as if never reloaded
            if (ed.saver.unanswered(k.note)) ed.load(k.note, store.text, k.cursor, false)
            else ed.moveTo(k.cursor)
            if (k.writing) view.noteEditor.goOn(k.writing)
            // Enter's own placing (the end of the note, the first time) would move the cursor kept
            view.noteEditor.placed = true
        }
        Qt.callLater(() => {
            if (place.live) return
            if (k.note === k.picked && k.y > 0) ed.scroll(k.y - ed.scrollY)
            // In one pane by now: the window had its size after the start, which showed the note (onOnePaneChanged)
            win.listOpen = !!k.listOpen
            win.navOpen = !!k.navOpen
            if (k.keys === "text") ed.focusText()
            else if (k.keys === "search") { list.field.forceActiveFocus(); list.field.cursorPosition = Math.min(k.queryCursor || 0, list.field.text.length) }
            else if (k.keys === "nav") nav.forceActiveFocus()
            finish()
        })
    }
    // The saves not answered and the renames after them, once, in the order they were asked for: all together, as a
    // file's second save counts on its first being asked right before it. Only once the note is open, if it comes:
    // a conflict in it is then held there, not put in a file of its own.
    property bool back: false
    function putBack() {
        if (back) return
        back = true
        // A window from before #5083 kept the open note's text alone: the update that brings this reloads it
        const old = typeof kept.text === "string" ? [{ kind: "save", id: kept.note, text: kept.text, base: kept.base }] : []
        ed.putBack(kept.unsaved || old)
        for (const r of kept.refiles || []) win.refile(r.id, r.was)
    }
    // Closed before all is back: a reload that comes first must hear of it (#5084)
    function closing() { place.amend({ closing: how, last: last }) }
    // Closed before the reload, or since: now it may go
    function finish() {
        if (place.live) return
        place.done()
        if (win.quitting) win.quit(how === "close")
    }
    // No list, or the note's file can't be read: kept as it is, a moment after
    Timer { interval: 4000; running: root.kept !== null && !place.live; onTriggered: { root.putBack(); root.finish() } }
}
