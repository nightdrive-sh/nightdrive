import QtQuick
import qs
import qs.kit

// The open note, laid out as Mail's message: its buttons in the bar at the top (NoteBar), then the note in NoteEditor,
// its header (NoteHeader: title, when it was saved, its file) over its text, formatted as it reads and written in so.
// There is no reading view apart from it (#4136): the note shown is always in the editor, the keyboard in the list's
// keys (shell.qml's: j k, n, d, r, /) until Enter or a click puts it in the text, and Esc there gives them back.
// Apostrophe is still a click away (Open in Apostrophe).
Item {
    id: root
    required property QtObject c
    required property QtObject store
    property bool onePane: false
    property var marks: []                     // a search's words, marked where they are in the note
    signal back()
    signal newNote()                           // New: an untitled note, written in at once (shell.qml)
    signal rename()                            // Rename and Trash: shell.qml's, which wait for a save running
    signal renamed(string id, string title)    // the title written in the header: shell.qml renames the file
    signal trash()
    signal message(string text, bool danger)   // for the window's toast
    signal tagPicked(string tag)               // ⌘ and a click on a #tag in the note: its notes in the list (Store.pickTag)
    signal claudeAsked()
    property bool claudeButton: false          // the button that brings Claude beside the note (NotesClaude)
    property bool claudeAsks: false            // it waits for an answer there
    signal wroteIn(string id, string was)      // NoteEditor's: its file may follow its title (shell.qml)
    readonly property var note: store.note
    readonly property int margin: width < 520 ? 24 : 40
    // The keyboard is in the text: the keys are the editor's, and shell.qml's reading keys wait
    readonly property bool editing: editor.focused
    // The title written in where it is (NoteHeader, over the text)
    readonly property bool renaming: editHeader !== null && editHeader.renaming
    property var editHeader: null
    readonly property bool busy: editor.busy   // a save still running: quitting waits for it
    readonly property alias noteEditor: editor // for the window's test (noteview_test.py)

    // The note shown, in the editor once its file has been read (not before: it would start from an empty text).
    // Another note shown leaves the one in it first, if the window hasn't (a folder picked, the note trashed).
    function sync() {
        const n = note
        if (editor.open && n && editor.noteId === n.id) return
        // The same note under another name: the editor goes on in it once its file there has been read, and a save
        // still running under the old name has answered. Leaving it would save into a file that is gone (#4782).
        const m = store.moved
        if (m && editor.open && editor.noteId === m.from && (!n || n.id === m.to)) {
            if (!n || store.textId !== n.id || editor.busy) return
            const unsaved = editor.markdown.dirty
            editor.follow(n.id, store.text, n.title)
            store.moved = null                 // last: it calls this again, the editor in the new name by then
            if (m.elsewhere && unsaved) message("Renamed or moved elsewhere: you are writing in " + n.id, false)
            return
        }
        if (m) store.moved = null
        if (editor.open) { if (!editor.conflicted) editor.end(); editor.close() }
        if (n && store.textId === n.id && !editor.open) editor.begin(n.id, store.text, false, n.title)
    }
    Connections {
        target: root.store
        function onNoteChanged() { root.sync() }
        function onTextIdChanged() { root.sync() }
        function onMovedChanged() { root.sync() }
    }
    onBusyChanged: if (!busy && store.moved) sync()
    Component.onCompleted: sync()

    // Enter: the keyboard into the text
    function edit() { editor.write() }
    // A note New has just made (notes create's answer): written in at once, its title first
    function editNew(note) { editor.close(); editor.begin(note.id, note.text, true, note.title) }
    // The note about to be left (another shown, renamed, trashed, quitting), saved first, and the keyboard out of its
    // text. Not with a conflict unsettled: leaving would drop the text that wasn't saved. refile: NoteEditor.end's
    function leave(refile) {
        if (editor.conflicted) {
            message("Saved elsewhere while you wrote: keep yours or theirs first", true)
            return false
        }
        editor.end(refile)
        if (editor.focused) forceActiveFocus()
        return true
    }
    // Esc in the text, a search, the folders: the keyboard out of the text, what was written saved now
    function release() {
        if (editor.open && !editor.conflicted) editor.flush(false)
        if (editor.focused) forceActiveFocus()
    }
    // ⌘Z while the keys aren't in the text: the last change when it came from outside the window, Claude's as a rule
    function undoOutside(redo) { return editor.markdown.undoOutside(redo) }
    function flush(close) { editor.flush(close) }
    // Rename: the title written in where it is, all of it selected. Not while the list has the whole window (one pane).
    function renameTitle() {
        if (!editHeader || width <= 0) return false
        editHeader.rename(true)
        return true
    }

    // The heading the note starts with is its title, which the header shows already: how long it is, with the blank
    // lines after it, or 0 for none (kept out of the text the editor shows, NoteEditor.split). As store.title_of reads
    // it, not compared with the list's title: a heading changed elsewhere comes here before the list has it, and would go
    // into the text, where ⌘Z took it out of the note (#5131)
    function titleLength(t) {
        const m = t.match(/^\s*#{1,6}[ \t]+\S[^\n]*(\n|$)/)
        if (!m) return 0
        return m[0].length + t.slice(m[0].length).match(/^(?:[ \t]*\n)*/)[0].length
    }
    function scroll(d) { editor.scroll(d) }
    function home() { editor.scroll(-1e9) }

    NoteBar {
        id: header
        z: 2                                   // its buttons' tips lie over the note under it
        width: parent.width
        c: root.c
        onePane: root.onePane
        editing: root.editing || editor.blankNew || editor.conflicted
        hasNote: !!root.note
        conflicted: editor.conflicted
        status: editor.status
        margin: root.margin
        claudeButton: root.claudeButton
        claudeAsks: root.claudeAsks
        onClaudeAsked: root.claudeAsked()
        onBack: root.back()
        onNewNote: root.newNote()
        onRename: root.rename()
        onTrash: root.trash()
        onApostrophe: root.store.edit()
        onKeepTheirs: editor.keepTheirs()
        onKeepMine: editor.keepMine()
    }

    NoteEditor {
        id: editor
        anchors.top: header.bottom; anchors.bottom: parent.bottom
        width: parent.width
        c: root.c
        store: root.store
        margin: root.margin
        topMargin: 28
        words: root.marks
        split: t => root.titleLength(t)
        // The title written in where it is renames the note (shell.qml's renameTo, which saves what is written first)
        header: Component {
            NoteHeader {
                c: root.c
                note: root.note
                folder: root.store.folder
                onRenamed: (id, title) => root.renamed(id, title)
                onDone: root.forceActiveFocus()
                Component.onCompleted: root.editHeader = this
                Component.onDestruction: if (root.editHeader === this) root.editHeader = null
            }
        }
        onDone: root.release()
        onMessage: (text, danger) => root.message(text, danger)
        onWroteIn: (id, was) => root.wroteIn(id, was)
        onTagClicked: tag => root.tagPicked(tag)
    }

    // The address a hovered link goes to, as a browser shows it: a link's text can name another address than its own
    // (a note Claude wrote, or one from the web), and this is the one a click opens (#1930)
    Rectangle {
        visible: editor.hoveredLink !== "" && !/^(box|tag):/.test(editor.hoveredLink)
        anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 8
        width: Math.min(linkText.implicitWidth + 20, parent.width - 16); height: linkText.implicitHeight + 10
        radius: 6; color: root.c.solid; border.width: 1; border.color: root.c.divider
        Text {
            id: linkText
            anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
            verticalAlignment: Text.AlignVCenter; elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: editor.hoveredLink
            font.family: root.c.font; font.pixelSize: Theme.size.caption; color: root.c.dim
        }
    }

    AppEmpty {
        readonly property bool none: !root.store.error && !root.store.notes.length
        visible: root.store.loaded && !root.note
        anchors.centerIn: parent
        room: parent.width - 48
        c: root.c
        size: 13
        title: none ? "No notes in " + root.store.folder + " yet." : ""
        text: root.store.error || (none ? "New (n) writes one, and Claude can too."
            : root.store.shown.length ? "Pick a note to open it." : "")
    }
}
