import QtQuick
import Quickshell
import qs.kit

// Where Contacts is, kept over Quickshell's reload on save (#4178, the kit's AppKeep): the account or group picked,
// the contact open, the search with its words and the keys in it, the sidebar and the card as shown, and a contact
// being edited, as typed, with its field and cursor. Without it a reload opened the first contact of All contacts and
// dropped an edit. A Scope beside the window: a reload reaches a PersistentProperties there, not inside a window.
// And the edit over the window's end too, a crash or a kill (#5048, the kit's AppDraft): the next window opens the
// editor with it. quit() is the window's way out, with the last words on the disk.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var searchField     // the list's AppSearchField
    required property var editor          // ContactEditor

    property var kept: null
    // EditField writes the draft in place, which tells no one: while the editor is open its draft is read again each
    // second, and right before a reload and a close
    property int tick: 0
    function quit() { tick++; draft.quit() }

    AppDraft {
        id: draft
        name: "contacts"
        wait: !keep.live
        value: { root.tick; return root.win.editing && root.editor.dirty() ? root.editor.place() : null }
        ready: root.win.loaded && !root.win.editing && !root.win.showSettings && root.win.accounts.length > 0
        leave: () => root.quit()
        put: (edit, reloaded) => {
            if (root.win.editing) return reloaded       // keep below has it
            if (!root.win.loaded) return false          // a reload whose first read is late: once it has come
            root.win.editing = true
            root.editor.resume(edit)
            root.win.say("Not saved last time: here it is again.")
            return true
        }
        onFailed: why => root.win.say(why)
    }
    Timer { interval: 1000; repeat: true; running: root.win.editing; onTriggered: root.tick++ }

    AppKeep {
        id: keep
        name: "contacts"
        wait: true
        state: {
            const w = root.win, s = w.sources[w.source] || {}
            root.tick
            return {
                source: w.source, sourceId: s.kind + ":" + (s.id || ""), contact: w.contact ? w.contact.id : "",
                query: root.searchField.text, inField: root.searchField.focus, cursor: root.searchField.cursorPosition,
                sidebar: w.sidebarChoice, cardOpen: w.cardOpen,
                edit: w.editing ? root.editor.place() : null
            }
        }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            // Before the first read: it picks the source by place, filters by the words and stays on keepNext
            const w = root.win
            w.source = k.source || 0
            w.keepNext = k.contact || ""
            root.searchField.text = k.query || ""
            w.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
        }
    }

    // The first read has come: the source by its id (the accounts or groups may have moved), the card, the keys, the edit
    Connections {
        target: root.win
        enabled: root.kept !== null && !keep.live
        function onLoadedChanged() {
            const k = root.kept, w = root.win
            const i = w.sources.findIndex(s => s.kind + ":" + (s.id || "") === k.sourceId)
            if (i >= 0 && i !== w.source) { w.source = i; w.filter(k.contact) }
            Qt.callLater(() => {
                if (k.cardOpen) w.openCard()
                if (k.edit && k.edit.draft) { w.editing = true; root.editor.resume(k.edit) }
                else if (k.inField) { root.searchField.forceActiveFocus(); root.searchField.cursorPosition = Math.min(k.cursor || 0, root.searchField.text.length) }
                keep.done()
            })
        }
    }
    Timer { interval: 5000; running: root.kept !== null && !keep.live; onTriggered: keep.done() }
}
