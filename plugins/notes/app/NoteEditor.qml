import QtQuick
import qs
import qs.kit

// Writing a note in the window: the kit's MarkdownEditor (the note formatted as it reads and written in so, the editor's
// help and the floating format bar, saving by itself through `notes write`, a change made elsewhere taken in or held as
// a conflict) where the reading view was, with its header over the text and the same font, width, margins and room
// between lines, so the note doesn't move (#4092). What is Notes' own is
// here: the note's file watched through Store, and what happens to a note when the editor leaves it.
//
// A note made here (New) and left empty, its heading alone or nothing at all, is deleted when the editor leaves it
// rather than kept as clutter in the folder: by `notes discard`, only while the file is still what the editor last saw.
// Any other note left says so (wroteIn), with the title it had when writing began: the window then names its file
// after the title it has now, if it was named after that one (`notes refile`): a new note is "Untitled.md" until then.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property int margin
    signal done()                              // Esc: back to reading
    signal message(string text, bool danger)   // for the window's toast
    signal wroteIn(string id, string was)      // a note written in, left and saved: was is its title at begin()
    property alias header: ed.header           // the note's header over its text, as reading has it (NoteView)
    property alias split: ed.split             // the title's heading, which the header shows, kept out of the text
    property alias topMargin: ed.topMargin

    readonly property string noteId: ed.fileId // the note being written, fixed while the editor is open
    property string was: ""                    // its title when writing began
    readonly property bool conflicted: ed.conflicted
    readonly property bool open: ed.open
    readonly property bool busy: ed.busy
    property string fresh: ""                  // a new note's text as notes create made it; "" for any other note
    readonly property bool blankNew: open && fresh !== "" && (ed.text.trim() === "" || ed.text.trim() === fresh.trim())
    // The title as it is being written, for the header: the first line's heading
    readonly property string heading: {
        const m = ed.text.match(/^\s*#{1,6}[ \t]+(.*?)[ \t#]*(\n|$)/)
        return m ? m[1] : ""
    }
    readonly property string status: blankNew && !ed.conflicted ? "New: kept once you write in it" : ed.status

    // isNew: made by New just now, so the cursor goes after its "# " (its title to write) or below its heading, and
    // the note goes again if it is left empty
    function begin(id, text, isNew, title) {
        was = title
        fresh = isNew ? text : ""
        // At the end (MarkdownEditor's -1): a note is mostly added to, and the title is at its top. A new one's is all
        // there is, so its line below; or, still to be written, after its "# ".
        const first = text.split("\n")[0]
        ed.load(id, text, !isNew ? -1 : /^#+\s*$/.test(first) ? first.length : text.length)
    }
    // closing: the window is going, so text that can't be saved into its note goes into a note of its own
    function flush(close) {
        if (close) ed.closing = true
        if (blankNew && ed.closing) { ed.stopSaving(); discard() }
        else ed.flush(close)
    }
    // refile false: the window renames or trashes the note next, so its file isn't named after its title first
    function end(refile) {
        if (blankNew) discard()
        else { const id = noteId; ed.flush(); if (refile !== false) wroteIn(id, was) }
        ed.clear(); fresh = ""
    }
    // Out of the list at once; the list read again once the file is gone, or kept (saved elsewhere meanwhile)
    function discard() { ed.saver.discard(noteId, ed.base); store.drop(noteId) }

    function focusText() { ed.focusText() }
    function keepMine() { ed.keepMine() }
    function keepTheirs() { ed.keepTheirs(store.text) }

    // The file changed: Store has read it again (its FileView watches it)
    function outside() {
        if (!open || !store.note || store.note.id !== noteId || store.textId !== noteId) return
        ed.outside(store.text)
    }
    Connections { target: root.store; function onTextChanged() { root.outside() } }

    MarkdownEditor {
        id: ed
        anchors.fill: parent
        c: root.c
        command: root.store.command
        margin: root.margin
        asideTitle: root.store.note ? root.store.note.title : root.noteId
        onDone: root.done()
        onMessage: (text, danger) => root.message(text, danger)
        onSaved: root.outside()                             // anything saved elsewhere since
    }
    Connections { target: ed.saver; function onDiscarded(id, gone) { root.store.refresh() } }
}
