import QtQuick
import Quickshell
import qs.kit

// Where Contacts is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the account or group picked,
// the contact open, the search with its words and the keys in it, the sidebar and the card as shown, and both scrolls.
// After the user closed the window only the account or group stays, its first contact shown.
// Over Quickshell's reload on save (#4178) also a contact being edited, as typed, with its field and cursor. A Scope
// beside the window: a reload reaches a PersistentProperties there, not inside a window.
// And the edit over the window's end too, a crash or a kill (#5048, the kit's AppDraft): the next window opens the
// editor with it. quit() is the window's way out, with the last words on the disk.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var searchField     // the list's AppSearchField
    required property var editor          // ContactEditor
    required property var view            // the list's ListView
    required property var card            // ContactCard

    property var kept: null
    readonly property bool live: place.live                // all is back
    // EditField writes the draft in place, which tells no one: while the editor is open its draft is read again each
    // second, and right before a reload and a close
    property int tick: 0
    function close() { place.close() }
    function leave() { place.leave() }
    function quit() { tick++; draft.quit() }

    AppDraft {
        id: draft
        name: "contacts"
        wait: !place.live
        value: { root.tick; return root.win.editing && root.editor.dirty() ? root.editor.place() : null }
        ready: root.win.loaded && !root.win.editing && !root.win.showSettings && root.win.accounts.length > 0
        leave: () => { root.leave(); root.quit() }
        put: (edit, reloaded) => {
            if (root.win.editing) return reloaded       // the place below has it
            if (!root.win.loaded) return false          // a reload whose first read is late: once it has come
            root.win.editing = true
            root.editor.resume(edit)
            root.win.say("Not saved last time: here it is again.")
            return true
        }
        onFailed: why => root.win.say(why)
    }
    Timer { interval: 1000; repeat: true; running: root.win.editing; onTriggered: root.tick++ }

    KeepScroll {
        id: listScroll
        view: root.view
        ids: root.win.shown.map(x => x.id)
        of: root.win.source + " " + root.searchField.text
        // As the kit's own, but for the letters between the rows: the row under one that is at the top, and its place
        // measured from the row itself, as positionViewAtIndex goes to the letter over it
        function now() {
            const v = view, y = v.contentY
            if (!v.count || y <= v.originY) return null
            let n = -1
            for (let d = 0; n < 0 && d <= 60; d += 10) n = v.indexAt(v.width / 2, y + d)
            const row = n >= 0 ? v.itemAtIndex(n) : null
            return row && ids[n] !== undefined ? { id: ids[n], dy: Math.round(y - row.y), row: n } : null
        }
        function scrollTo(v, at) {
            v.forceLayout()
            if (!v.count) return
            const i = ids.indexOf(at.id), n = i >= 0 ? i : Math.min(at.row, v.count - 1)
            v.positionViewAtIndex(n, ListView.Beginning)
            const row = v.itemAtIndex(n)
            if (row) v.contentY = Math.min(row.y + at.dy, Math.max(v.originY - v.topMargin, v.originY + v.contentHeight + v.bottomMargin - v.height))
        }
    }
    KeepScroll { id: cardScroll; view: root.card; of: root.win.contact ? root.win.contact.id : "" }

    AppPlace {
        id: place
        name: "contacts"
        wait: true
        // Until the first read it is still the kept one's: a start slower than the timer below would write All contacts
        readonly property string sourceId: { if (!root.win.loaded && root.kept) return root.kept.sourceId || ""; const s = root.win.sources[root.win.source] || {}; return s.kind + ":" + (s.id || "") }
        rest: ({ sourceId: sourceId })
        state: {
            const w = root.win
            return {
                sourceId: sourceId, contact: w.contact ? w.contact.id : "",
                query: root.searchField.text, inField: root.searchField.focus, cursor: root.searchField.cursorPosition,
                sidebar: w.sidebarChoice, cardOpen: w.cardOpen, list: listScroll.place, card: cardScroll.place
            }
        }
        more: { root.tick; return { edit: root.win.editing ? root.editor.place() : null } }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            // Before the first read: it filters by the words and stays on keepNext
            const w = root.win
            w.keepNext = k.contact || ""
            root.searchField.text = k.query || ""
            w.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
        }
    }

    // The first read has come: the source by its id (the accounts or groups may have moved; gone, All contacts), the
    // card, the scrolls, the keys, the edit
    Connections {
        target: root.win
        enabled: root.kept !== null        // also after the timer below: the source comes all the same
        function onLoadedChanged() {
            const k = root.kept, w = root.win
            w.source = Math.max(0, w.sources.findIndex(s => s.kind + ":" + (s.id || "") === k.sourceId))
            Qt.callLater(root.putBack)
        }
    }
    function putBack() {
        if (place.live) return
        const k = kept, w = win
        // Gone meanwhile: its list, at its top
        if (w.contact && w.contact.id === k.contact) {
            // Before the window has its size: a narrow one then shows the card
            w.cardOpen = !!k.cardOpen
            listScroll.resume(k.list)
            cardScroll.resume(k.card)
        }
        if (k.edit && k.edit.draft) { w.editing = true; editor.resume(k.edit) }
        // Not over what was asked for meanwhile (`contacts new`, `contacts settings`)
        else if (w.editing || w.showSettings) {}
        else if (k.inField) { searchField.forceActiveFocus(); searchField.cursorPosition = Math.min(k.cursor || 0, searchField.text.length) }
        else if (w.cardOpen) card.forceActiveFocus()
        place.done()
    }
    // Something else asked for before it was back (`contacts show`, `search`): that is where the user is
    function drop() {
        if (!kept || place.live) return
        win.keepNext = ""
        win.source = 0
        searchField.text = ""
        kept = null
        place.done()
    }
    Timer { interval: 5000; running: root.kept !== null && !place.live; onTriggered: place.done() }
}
