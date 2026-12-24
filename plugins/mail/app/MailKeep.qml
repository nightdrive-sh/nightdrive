import QtQuick
import Quickshell
import qs.kit

// Where Mail is, kept over a restart, an update and a crash (the kit's AppPlace, #5905): the account, the folder, the
// thread open, the search with its scope, text and cursor and the keys in it, the list's and the thread's scroll, the
// folders and the reader as shown and the view (h). After the user closed the window only the account and the folder
// stay. Over Quickshell's reload on save (#4178) also the writing window with what is written in it, its field and
// cursor; a restart saves that in Drafts instead (Writing.quit), and a crash leaves what AutoSave had saved.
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
    readonly property bool live: place.live     // all is back
    // The account to open on (shell.qml's loadAccounts), until it is known
    readonly property string account: kept && !place.live ? kept.account || "" : ""
    // One of the user's own folders, or a search in all of them: the first read waits until they are known
    // (loadAccounts), as its query names them
    readonly property bool needsFolders: kept !== null && !place.live
        && (!win.mailFolders.some(f => f.dir === win.folderDir) || !!kept.search && kept.searchAll !== false)
    // The user, or a notification, went somewhere else before that read: that is where they are
    function drop() {
        if (!kept || place.live || pending) return
        win.folderDir = win.folders[win.folder].dir
        place.done()
    }
    function close() { place.close() }
    function leave() { place.leave() }
    // The thread to open on the first read (shell.qml's reload), once
    function takeThread() {
        if (!kept || place.live || pending) return ""
        pending = true
        return kept.thread || ""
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

    AppPlace {
        id: place
        name: "mail"
        wait: true
        shown: root.win.visible         // started for a message alone, Mail has no place of its own until it is opened
        rest: ({ account: root.win.account.id, folder: root.win.folderDir })
        state: {
            const w = root.win, t = w.picked.length === 0 ? w.threads[w.current] : null
            return {
                account: w.account.id, folder: w.folderDir, thread: t ? t.thread : "",
                search: w.search.text, searchCursor: w.search.cursorPosition, searchAll: w.searcher.all,
                typing: w.search.focus, readerOpen: w.readerOpen, folders: w.foldersChoice, html: w.htmlMode,
                list: listScroll.place, reader: readerScroll.place, claude: w.claudeShown
            }
        }
        more: {
            const s = { compose: null, throwing: root.writer.throwing }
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
            if (!k || !k.account && !k.folder) { done(); return }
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

    KeepScroll {
        id: listScroll
        view: root.win.list
        ids: root.win.threads.map(t => t.thread)
        of: root.win.account.id + "/" + root.win.folderDir + "/" + root.win.search.text
    }
    // The thread's messages come after the list, and their pictures and pages after them
    KeepScroll {
        id: readerScroll
        view: root.win.readerView
        of: { const t = root.win.threads[root.win.current]; return t ? t.thread : "" }
    }
    // The first read's list has come and the thread is opening: the scrolls and the keys go back once it is laid out.
    // A thread gone meanwhile (archived on a phone), or another one asked for (a notification): the list as that has it
    Connections {
        target: root.win
        enabled: root.pending && !place.live
        function onReloaded() {
            const k = root.kept
            Qt.callLater(() => {
                if (place.live) return
                const w = root.win, t = w.threads[w.current]
                if (k.thread && t && t.thread === k.thread) {
                    // In one pane by now: the window had its size after the start, which showed the list (onOnePaneChanged)
                    if (w.onePane && k.readerOpen && !w.readerOpen) { w.readerOpen = true; w.mailReading.open(w.current, null, { quiet: true }) }
                    w.htmlMode = k.html || 0
                    listScroll.resume(k.list)
                    readerScroll.resume(k.reader)
                }
                if (k.typing && w.search.text === k.search) { w.search.forceActiveFocus(); w.search.cursorPosition = Math.min(k.searchCursor || 0, w.search.text.length) }
                place.done()
            })
        }
    }
    // No first read at all (notmuch hangs): Mail goes on, and its place with it
    Timer { interval: 30000; running: root.kept !== null && !place.live; onTriggered: place.done() }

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
