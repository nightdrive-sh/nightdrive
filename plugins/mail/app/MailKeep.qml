import QtQuick
import Quickshell
import qs.kit

// Where Mail is, kept over Quickshell's reload on save (#4178, the kit's AppKeep): the account, the folder, the thread
// open, the search with its scope, text and cursor and the keys in it, the list's and the thread's scroll, the folders
// and the reader as shown, the view (h), and the writing window with what is written in it, its field and cursor.
// Without it a reload opened the inbox's first thread, and a message being written lost what AutoSave hadn't saved.
// Mail reads its threads before it can open one: shell.qml asks account and takeThread() on its first read, and the
// rest goes back once that read's list has come. A Scope beside the windows: a reload reaches a PersistentProperties
// there, not inside a window.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var composeWin      // ComposeWindow
    required property var writer          // Writing

    readonly property var composer: composeWin.composer
    property var kept: null
    // The account to open on (shell.qml's loadAccounts), until it is known
    readonly property string account: kept && !keep.live ? kept.account || "" : ""
    // The thread to open on the first read (shell.qml's reload), once
    function takeThread() {
        if (!kept || keep.live || !kept.thread || pending) return ""
        pending = true
        return kept.thread
    }
    property bool pending: false

    // The writing window's field that had the keys last: they move between its fields, and none has them while
    // the window is behind another
    property string composeField: "body"
    Connections {
        target: root.composer.to
        function onActiveFocusChanged() { if (root.composer.to.activeFocus) root.composeField = "to" }
    }
    Connections {
        target: root.composer.cc
        function onActiveFocusChanged() { if (root.composer.cc.activeFocus) root.composeField = "cc" }
    }
    Connections {
        target: root.composer.bcc
        function onActiveFocusChanged() { if (root.composer.bcc.activeFocus) root.composeField = "bcc" }
    }
    Connections {
        target: root.composer.subject
        function onActiveFocusChanged() { if (root.composer.subject.activeFocus) root.composeField = "subject" }
    }
    Connections {
        target: root.composer.bodyEdit
        function onActiveFocusChanged() { if (root.composer.bodyEdit.activeFocus) root.composeField = "body" }
    }
    function fieldItem(name) { return { to: composer.to, cc: composer.cc, bcc: composer.bcc, subject: composer.subject }[name] || composer.bodyEdit }

    AppKeep {
        id: keep
        name: "mail"
        wait: true
        state: {
            const w = root.win, t = w.picked.length === 0 ? w.threads[w.current] : null
            const s = {
                account: w.account.id, folder: w.folderDir, thread: t ? t.thread : "",
                search: w.search.text, searchCursor: w.search.cursorPosition, searchAll: w.searcher.all,
                typing: w.search.focus, readerOpen: w.readerOpen, folders: w.foldersChoice, html: w.htmlMode,
                listY: w.list.contentY - w.list.originY, readerY: w.readerView.contentY, compose: null,
                throwing: root.writer.throwing, claude: w.claudeShown
            }
            if (root.composeWin.visible) {
                const f = root.fieldItem(root.composeField)
                s.compose = { heading: root.composer.heading, fields: root.composer.fields(), replyId: root.composer.replyId,
                              forwardId: root.composer.forwardId, outside: root.composer.outside, showCc: root.composer.showCc,
                              autoSaved: root.composer.autoSaved, saved: root.composeWin.autosave.saved,
                              held: root.writer.outbox.held,
                              field: root.composeField, cursor: f.cursorPosition }
            }
            return s
        }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            // Before the first read: its query is the folder's or the search's
            const i = root.win.folders.findIndex(f => f.dir === k.folder)
            if (i >= 0) root.win.folder = i
            root.win.folderDir = k.folder || "INBOX"
            root.win.search.text = k.search || ""
            root.win.searcher.all = k.searchAll !== false
            root.win.foldersChoice = k.folders === undefined ? null : k.folders
            root.win.readerOpen = !!k.readerOpen
            root.win.claudeShown = !!k.claude
            if (k.compose) root.resumeCompose(k.compose)
            if (k.throwing && k.throwing.length) { root.writer.throwing = k.throwing; root.writer.throwAway(k.throwing) }
        }
    }

    // The first read's list has come and the thread is opening: the scrolls and the keys go back once it is laid out
    Connections {
        target: root.win
        enabled: root.pending && !keep.live
        function onReloaded() {
            const k = root.kept
            Qt.callLater(() => {
                const w = root.win
                w.list.forceLayout()
                w.list.contentY = w.list.originY + Math.max(-w.list.topMargin, Math.min(k.listY || 0,
                    w.list.contentHeight + w.list.bottomMargin - w.list.height))
                if (k.typing) { w.search.forceActiveFocus(); w.search.cursorPosition = Math.min(k.searchCursor || 0, w.search.text.length) }
                w.htmlMode = k.html || 0
                // The thread's messages come after the list: its scroll once they are drawn
                Qt.callLater(() => { if (k.readerY > 0) w.readerView.contentY = Math.min(k.readerY, Math.max(0, w.readerView.contentHeight - w.readerView.height)) })
                keep.done()
            })
        }
    }
    // No first read with a thread to open (an empty folder): kept as it is, a moment after
    Timer { interval: 3000; running: root.kept !== null && !keep.live; onTriggered: keep.done() }

    // The message being written, as it was: its copies in Drafts (draft_id, and copies of a save cut off), what AutoSave last saved, so an edit not yet
    // saved is saved again, and the field and cursor
    function resumeCompose(c) {
        writer.outbox.holdAgain(c.held || null)
        composer.start(c.heading, c.fields)
        composer.replyId = c.replyId || ""
        composer.forwardId = c.forwardId || ""
        composer.outside = c.outside || []
        writer.markOutside(c.fields.in_reply_to)     // the reload may have cut the lookup off
        composer.showCc = !!c.showCc || composer.cc.text !== ""
        writer.showCompose()
        composer.autoSaved = !!c.autoSaved
        composeWin.autosave.saved = c.saved || ""
        if (composer.copies.length || composeWin.autosave.snap() !== composeWin.autosave.saved) composeWin.autosave.edited()
        composeField = c.field || "body"
        Qt.callLater(() => {
            const f = fieldItem(composeField)
            f.forceActiveFocus()
            f.cursorPosition = Math.min(c.cursor || 0, f.text.length)
        })
    }
}
