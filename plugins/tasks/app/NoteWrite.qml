import QtQuick
import Quickshell
import qs
import qs.kit
import "kit/ListEdit.js" as ListEdit

// A task's note on its page, written in where it shows (#5003): the kit's MarkdownEditor, as Notes' (the note formatted
// as it reads, the format bar over a selection, ⌘B ⌘I ⌘K, Ctrl+1 … 6), saving by itself a moment after typing stops
// through `tasks note write` (lib/note_write.py). A session's note_append or another window's change while it is
// written in is merged in by lines when it is saved (the editor's merges); only lines both changed are a conflict,
// held for Keep mine or Keep theirs. Nothing is saved for a note only looked at, so its text stays as it was, byte for
// byte. What is Tasks' own is here: which task's note it is, the window's read of it (outside()), a conflict's
// text kept with its task when the page moves on (draft()) instead of being lost, and the files named in what was
// written, told once the keys leave the note (leftNote(), `tasks note given`) rather than at each save while typing.
//
// The editor is as tall as its text (fit), in NoteView's column with the steps and the tasks inside: caretMoved
// tells the view where the cursor is, to keep it in sight.
Item {
    id: root
    required property var c
    property var task: ({})
    property var tasks: []                      // the window's: a task's #number in the messages
    signal done()                               // Esc or ⌘S in the text: the keys back to the page
    signal message(string text, bool danger)    // for the window's toast
    signal written(string id, string text)      // saved: the window shows it until its next read (Reads.patch)
    signal openNumber(int n)                    // ⌘ and a click on a #number
    signal caretMoved(real top, real bottom)    // in this item's coordinates
    signal leftNote(string id, string before, string text)     // written in and left: the note then and now
    signal swapPane()                           // ⇧Tab off an indented list line: over to Claude's side (#5159)
    // ⌘V (#5570): the clipboard's files or picture become the task's attachments (NoteView's Attachments), nothing in the
    // text; only text is pasted into it. null: the editor's own paste
    property var attachments: null

    readonly property string taskId: task.id || ""
    // The note as the window read it, with \n line ends as the editor gives them back (else it reads as changed)
    readonly property string note: plain(task.note)
    function plain(t) { return (t || "").replace(/\r\n?/g, "\n") }

    readonly property bool focused: ed.focused
    readonly property bool typing: ed.typing
    readonly property bool conflicted: ed.conflicted
    readonly property bool dirty: ed.dirty
    readonly property bool busy: ed.busy
    readonly property string text: ed.text
    readonly property string base: ed.base
    readonly property int cursor: ed.cursor
    readonly property string status: ed.status
    readonly property bool empty: ed.text === ""
    readonly property alias editor: ed          // for the window's test (note_edit_test.py)
    implicitHeight: ed.implicitHeight

    property string shown: ""                   // the task whose note is in the editor
    // The editor's file: the task's id, as a number may change (a sync renumbers one of two that got the same, and
    // the save would go to the other task); the messages name its #number
    function fileOf(t) { return t.id || "" }
    function numberOf(id) {
        const t = id === taskId ? task : tasks.find(x => x.id === id)
        return t && t.number ? "#" + t.number : "a task"
    }

    // The note when the keys came into it, for leftNote(): what files the user named in it is told once they leave
    property bool begun: false
    property string began: ""
    onFocusedChanged: {
        if (focused && !begun) { begun = true; began = ed.text }
        else if (!focused) { settle(); if (ed.open) ed.flush() }      // saved as the keys leave it
    }
    // A press anywhere in the window (its PointHandler, through TaskPage.letGo): one outside the note takes the keys
    // out of it, as Esc does, so the list's and the page's keys work again; the press goes on to what is under it
    function letGo(scenePoint) { if (ed.focused && !ed.holds(scenePoint)) done() }
    // ⌘S (#5015): saved now (mine kept in a conflict, as the editor's own ⌘S), and the keys out of the note. Here and
    // not in the kit: in Notes and Story ⌘S goes on writing
    function saveKey(e) {
        if (e.key !== Qt.Key_S || !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) return false
        if (ed.conflicted) ed.keepMine()
        else { ed.flush(); message("Saved", false) }
        done()
        return true
    }
    // ⇧Tab (#5159): on an indented list line (or a selection with one) it outdents, as the editor's own; anywhere
    // else, where it did nothing, it goes over to Claude's side of the page. Asked of ListEdit as the editor asks it
    function backtab(e) {
        const shifted = e.key === Qt.Key_Backtab || (e.key === Qt.Key_Tab && (e.modifiers & Qt.ShiftModifier))
        if (!shifted || (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier))) return false
        const changes = ListEdit.shift(ed.text, ed.selectionStart, ed.selectionEnd, true)
        if (changes && changes.length) return false
        swapPane()
        return true
    }
    // Asked of paste.py first, so the text's paste waits for its answer (a moment, as in the Claude field)
    function pasteKey(e) {
        if (!attachments || !attachments.isPaste(e)) return false
        const id = shown
        attachments.paste(() => { if (shown === id && ed.focused) ed.paste() })
        return true
    }
    function settle() {
        if (begun && ed.open && ed.text !== began) leftNote(shown, began, ed.text)
        begun = false
    }

    // Another task on the page: what is written saves (a save not yet answered goes on in the background), and the new
    // one's note is read in; draft: its text left with a conflict before ({ text, base }), written in again
    function show(t, draft) {
        settle()
        if (shown && ed.open) ed.flush()
        shown = t.id || ""
        if (!shown) { ed.clear(true); return }
        if (draft) ed.resume(fileOf(t), draft.text, draft.base, draft.text.length, false)
        else ed.load(fileOf(t), plain(t.note), 0, false)
    }
    // A conflict's text when the page moves on: its task keeps it (TaskPage.noteDrafts), as a save can't take it
    function draft() { return ed.open && ed.conflicted && ed.dirty ? { text: ed.text, base: ed.base } : null }
    // A reload on save (ViewKeep, #4176): the text as it was, over the note it started from
    function resume(text, base, cursor, typing) {
        ed.resume(fileOf(task), text, base, cursor, typing)
    }
    // e: the keys into the text, at its end the first time
    function write() {
        if (!ed.open) return
        if (!ed.focused) ed.moveTo(ed.text.replace(/\s+$/, "").length)
        ed.focusText()
    }
    // What is written saved now (the window hidden or closing). close: the window goes, so a conflict's text is kept
    // in a task of its own inside this one (`tasks note create`), as no one is left to settle it
    function flush(close) { settle(); if (ed.open) ed.flush(close) }
    // Other tasks' conflicts left with them (TaskPage.noteDrafts) as the window goes: each in a task inside its own
    function keepAside(id, text) { ed.keepAside(id, text) }
    function keepMine() { ed.keepMine() }
    function keepTheirs() { ed.keepTheirs(note) }

    // The window read the note again: a change from elsewhere comes in, or merges with what is written here
    onNoteChanged: if (taskId === shown && ed.open) ed.outside(note)

    MarkdownEditor {
        id: ed
        anchors.left: parent.left; anchors.right: parent.right
        height: implicitHeight
        c: root.c
        // The window's changes are the user's (Cli.qml's NIGHTDRIVE_TASKS_BY), even when it was started from a session
        command: ["env", "NIGHTDRIVE_TASKS_BY=user", "python3", Quickshell.shellDir + "/../lib/cli.py", "note"]
        margin: 0
        maxWidth: 100000                        // the page's column is the width
        topMargin: 0
        fit: true
        merges: true
        numberLinks: true
        keyFilter: e => root.saveKey(e) || root.backtab(e) || root.pasteKey(e)
        asideTitle: (id, text) => "Note of " + root.numberOf(id)
        fileName: id => root.numberOf(id)
        asideArgs: id => ["--parent", id]
        onDone: root.done()
        onMessage: (text, danger) => root.message(text, danger)
        onTagClicked: tag => { if (/^\d+$/.test(tag)) root.openNumber(+tag) }
        onCaretMoved: (top, bottom) => root.caretMoved(top, bottom)
        onSaved: (id, text, answer) => root.written(root.shown, answer && typeof answer.text === "string" ? answer.text : text)
    }
}
