import QtQuick
import qs
import qs.kit

// The open note in the window: the kit's MarkdownEditor (the note formatted as it reads and written in so, the editor's
// help and the floating format bar, saving by itself through `notes write`, a change made elsewhere taken in or held as
// a conflict), with its header over the text. A note opens in it straight away, the keyboard still the list's (#4136):
// Enter or a click puts it in the text, Esc takes it out again (done). What is Notes' own is here: the note's file
// watched through Store, and what happens to a note when it is left.
//
// A note made here (New) and left empty, its heading alone or nothing at all, is deleted when it is left rather than
// kept as clutter in the folder: by `notes discard`, only while the file is still what the editor last saw. Any other
// note left once written in says so (wroteIn), with the title it had when it was opened: the window then names its
// file after the title it has now, if it was named after that one (`notes refile`): a new note is "Untitled.md" until
// then.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property int margin
    signal done()                              // Esc in the text: the keyboard back to the list's keys
    signal message(string text, bool danger)   // for the window's toast
    signal wroteIn(string id, string was)      // a note written in, left and saved: was is its title at begin()
    signal tagClicked(string tag)              // ⌘ and a click on a #tag
    property alias header: ed.header           // the note's header over its text (NoteView)
    property alias split: ed.split             // the title's heading, which the header shows, kept out of the text
    property alias topMargin: ed.topMargin
    property alias words: ed.words             // a search's words, marked in the text

    readonly property string noteId: ed.fileId // the note shown, fixed until begin() or close()
    property string was: ""                    // its title when it was opened
    property string started: ""                // its text then, or when it was last left: written in since if not this
    readonly property bool conflicted: ed.conflicted
    readonly property bool open: ed.open
    readonly property bool busy: ed.busy
    readonly property bool focused: ed.focused // the keyboard is in the text
    readonly property string hoveredLink: ed.hoveredLink
    readonly property alias markdown: ed       // for the window's test (noteview_test.py)
    property bool placed: false                // the cursor put somewhere since the note opened (a click, Enter)
    onFocusedChanged: if (focused) placed = true
    property string fresh: ""                  // a new note's text as notes create made it; "" for any other note
    // What end() goes by, as plain values: kept over a reload (NotesKeep), set once the note is open again
    readonly property var writing: ({ was: was, started: started, fresh: fresh })
    function goOn(w) { was = w.was; started = w.started; fresh = w.fresh }
    readonly property bool blankNew: open && fresh !== "" && (ed.text.trim() === "" || ed.text.trim() === fresh.trim())
    readonly property string status: blankNew && !ed.conflicted ? "New: kept once you write in it" : ed.status

    // isNew: made by New just now, so the keyboard goes in, the cursor after its "# " (its title to write) or below its
    // heading, and the note goes again if it is left empty. Any other note opens at its top, the keyboard left where
    // it is: the list's keys go on moving in the notes.
    function begin(id, text, isNew, title) {
        was = title
        started = text
        fresh = isNew ? text : ""
        placed = isNew
        const first = text.split("\n")[0]
        if (isNew) ed.load(id, text, /^#+\s*$/.test(first) ? first.length : text.length)
        else ed.load(id, text, 0, false)
    }
    // Enter: the keyboard into the text, at its end the first time (a note is mostly added to), else where it was
    function write() {
        if (!open) return
        if (!placed) ed.moveTo(ed.text.replace(/\s+$/, "").length)
        ed.focusText()
    }
    // closing: the window is going, so text that can't be saved into its note goes into a note of its own
    function flush(close) {
        if (close) ed.closing = true
        if (blankNew && ed.closing) { ed.stopSaving(); discard() }
        else ed.flush(close)
    }
    // The note left (another one shown, quitting): saved, or gone if it is a new one left empty. refile false: the
    // window renames or trashes the note next, so its file isn't named after its title first.
    function end(refile) {
        if (!open) return
        if (blankNew) { discard(); return }
        const id = noteId
        ed.flush()
        if (refile !== false && ed.text !== started) wroteIn(id, was)
        fresh = ""; started = ed.text
    }
    // The editor emptied for another note: what is still unsaved saved first, or with a conflict kept aside
    function close() {
        if (!open) return
        ed.flush(); ed.clear(); fresh = ""
    }
    // The note renamed or moved while it is open (Store.moved): written on in under its new name
    function follow(id, text, title) {
        const typed = ed.dirty
        ed.follow(id, text, t => {
            const m = t.match(/^\s*#{1,6}[ \t]+[^\n]*(\n|$)/)
            return m ? m[0].length + t.slice(m[0].length).match(/^(?:[ \t\r]*\n)*/)[0].length : 0
        })
        was = title                            // its file is named after this one now
        if (!typed) started = text             // nothing written since: leaving it needn't look at its name
        fresh = ""                             // a note named or put somewhere is kept, written in or not
    }
    // Out of the list at once (which shows another note), the list read again once the file is gone, or kept (saved
    // elsewhere meanwhile). The editor is emptied first: nothing of it is saved after.
    function discard() {
        const id = noteId, base = ed.base
        ed.stopSaving(); ed.clear(true); fresh = ""
        ed.saver.discard(id, base)
        store.drop(id)
    }

    function focusText() { ed.focusText() }
    function keepMine() { ed.keepMine() }
    function keepTheirs() { ed.keepTheirs(store.text) }
    function scroll(d) { ed.scroll(d) }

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
        tagLinks: true
        undoesOutside: true          // Claude's change beside it (NotesClaude) is one step of ⌘Z
        // Its pictures beside it, in its folder (#4141)
        filePath: fileId ? root.store.root + "/" + fileId : ""
        // The note's title as notes.py has it: its heading, else its file's name
        asideTitle: (id, text) => {
            const m = text.trim().split("\n")[0].match(/^#{1,6}\s+(.+?)\s*#*\s*$/)
            return m ? m[1] : id.replace(/^.*\//, "").replace(/\.md$/, "")
        }
        // In the note's own folder
        asideArgs: id => id.includes("/") ? ["--folder", id.slice(0, id.lastIndexOf("/"))] : []
        onDone: root.done()
        onMessage: (text, danger) => root.message(text, danger)
        onTagClicked: tag => root.tagClicked(tag)
        onSaved: root.outside()                             // anything saved elsewhere since
    }
    Connections { target: ed.saver; function onDiscarded(id, gone) { root.store.refresh() } }
}
