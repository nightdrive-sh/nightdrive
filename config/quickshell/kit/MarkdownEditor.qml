import QtQuick
import qs

// Writing a Markdown file in an app's window (Notes' note, Story's scene): its text as it is in the file, in a text field
// with the help of MarkdownHelp (lists go on with Enter, ⌘B ⌘I ⌘K, Tab nests) and the floating MarkdownFormatBar over a
// selection. Raw Markdown rather than formatted text: Qt's own Markdown editing would write every file back in its own
// dialect, and the file is the user's.
//
// It saves by itself a moment after typing stops, and whenever the app calls flush() (Esc, another file, quitting),
// through MarkdownSaver and the app's command (its `write`). base is the text the file had when the editor last read or
// wrote it: while the field still holds it nothing needs saving, and a save is only written over that text. A change
// made elsewhere meanwhile (Apostrophe, Claude) comes in through outside(): taken in when nothing here is unsaved, and
// otherwise held as a conflict for the user to settle, keepMine() or keepTheirs(). A window closing with a conflict
// unsettled keeps what was written in a file of its own (aside(), named after asideTitle), so nothing is lost.
//
// What the app adds stays in the app: Notes' new note left empty and its file named after its title (NoteEditor.qml).
// The app goes through the properties and functions here (text, cursor, focused, focusText, insert, edit, moveTo),
// never the text field inside: how the editor shows the Markdown is its own (#4092 makes it a preview written in
// directly). What an app draws over the text (Story's drafts, #4118) is its overlay, placed with rectAt and positionAt
// in the editor's own coordinates, and its keys come to keyFilter first: neither needs to know how the text is shown.
Item {
    id: root
    required property QtObject c
    required property var command               // MarkdownSaver's: the app's command, by its path, or a list
    property int margin: 40
    property int maxWidth: 760                  // the text's width at most: lines longer than that read badly
    property int topMargin: 24
    property string asideTitle: fileId          // what aside() names the file it keeps a conflicted text in
    signal done()                               // Esc
    signal message(string text, bool danger)    // for the window's toast
    signal saved(string id, string text, var answer)    // the command's answer to a save of this file

    property string fileId: ""                  // the file being written, fixed until load() or clear()
    property string base: ""
    property bool conflicted: false
    property bool closing: false                // the window is going: flush() keeps a conflicted text aside
    readonly property bool open: fileId !== ""
    readonly property bool dirty: open && area.text !== base
    readonly property bool busy: saver.busy
    readonly property string status: conflicted ? "Changed elsewhere" : saver.busy ? "Saving…" : dirty ? "Edited" : "Saved"
    readonly property string text: area.text            // the text as it is now, saved or not
    readonly property int cursor: area.cursorPosition   // where the cursor is in text
    readonly property bool focused: area.activeFocus    // the keyboard is in the text
    readonly property alias saver: saver                // its signals (Notes' discarded), and discard()

    function focusText() { if (open) area.forceActiveFocus() }
    // Text put in at the cursor, as if typed (one step of undo)
    function insert(text) { area.insert(area.cursorPosition, text) }
    // Changes in order, each [at, text] (an insert) or [at, -n] (n characters removed) in the text the ones before
    // left, as one step of ⌘Z; then the cursor at cursor (-1: where they left it)
    function edit(changes, cursor) {
        help.apply(changes)
        if (cursor >= 0) area.cursorPosition = Math.min(cursor, area.length)
    }
    // The cursor at a place in the text, in sight
    function moveTo(position) { area.deselect(); area.cursorPosition = Math.max(0, Math.min(position, area.length)) }

    // The overlay's places, in the editor's own coordinates: where a place in the text is shown now (its line's height),
    // and the place shown at a point. They change as it scrolls (scrollY) and as the text or its width does.
    readonly property real scrollY: flick.contentY
    readonly property real columnX: area.x              // the text's column: from here, columnWidth wide
    readonly property real columnWidth: area.width
    function rectAt(position) {
        const r = area.positionToRectangle(position)
        return Qt.rect(area.x + r.x, area.y + r.y - flick.contentY, r.width, r.height)
    }
    function positionAt(x, y) { return area.positionAt(x - area.x, y - area.y + flick.contentY) }
    // Drawn over the text and under the format bar, filling the editor: only what takes the mouse in it does
    property Component overlay: null
    // The app's keys in the text, before the editor's own: a function (event) that says true when it took the key
    property var keyFilter: null

    readonly property int saveDelay: 800        // ms after the last key: soon enough that little is ever unsaved

    // A file read in: its text, the cursor at cursor (-1: at the end, past the last newline: a text is mostly added to),
    // the keyboard in it unless focus is false (Story's tree opens files as its keys move)
    function load(id, text, cursor, focus) {
        autosave.stop()
        fileId = id
        base = text
        conflicted = false
        area.text = text
        help.reset()
        area.cursorPosition = cursor >= 0 ? Math.min(cursor, text.length) : text.replace(/\s+$/, "").length
        flick.contentY = 0
        if (focus !== false) area.forceActiveFocus()
    }
    // No file: the field empty, nothing to save (flush() first, when what was written should be kept)
    function clear() {
        autosave.stop()
        fileId = ""; base = ""; conflicted = false
        area.text = ""
        help.reset()
    }
    function flush(close) {
        autosave.stop()
        if (close) closing = true
        if (dirty && conflicted && closing) aside()
        else if (dirty && !conflicted) saver.save(fileId, area.text, base)
    }
    function stopSaving() { autosave.stop() }
    function aside() { saver.keepAside(fileId, asideTitle, area.text) }

    // The conflict's two ways out: theirs is the file's text as it is now
    function keepMine() { conflicted = false; saver.save(fileId, area.text, null) }
    function keepTheirs(theirs) { conflicted = false; take(theirs) }

    // The text in the field replaced (a change from elsewhere), the cursor kept where it was as far as it can be
    function take(text) {
        const at = area.cursorPosition
        base = text
        area.text = text
        help.reset()
        area.cursorPosition = Math.min(at, text.length)
    }

    // The file changed (the app's watch read it again): its text now. Not while a save of ours runs: the file then
    // holds our own text, and the save's answer says what it wrote.
    function outside(text) {
        if (!open || saver.busy || text === base) return
        if (text === area.text) base = text            // the file has what the field has
        else if (!dirty) take(text)
        else conflicted = true
    }

    MarkdownSaver {
        id: saver
        command: root.command
        onSaved: (id, text, answer) => {
            if (id !== root.fileId) return
            root.base = text
            root.saved(id, text, answer)
        }
        onConflict: (id, text) => {
            if (id !== root.fileId) {
                root.message("Not saved: " + id + " was changed elsewhere meanwhile", true)
                return
            }
            root.conflicted = true
            if (root.closing) root.aside()
        }
        onSetAside: (id, answer) => root.message("Changed elsewhere: what you wrote is in " + answer.id, false)
        onFailed: (id, message) => root.message(message, true)
    }

    // Lists, bold, italic and links as one types: the editor's keys go there first
    MarkdownHelp { id: help; area: area }

    Timer { id: autosave; interval: root.saveDelay; onTriggered: root.flush() }

    Flickable {
        id: flick
        TouchScroll { view: flick }
        anchors.fill: parent
        // No dragging with the mouse: a press and drag on the text doesn't move it (#4089). The wheel, the touchpad
        // (TouchScroll) and a finger on a touch screen still scroll.
        acceptedButtons: Qt.NoButton
        clip: true
        contentHeight: area.y + area.height + 48
        boundsBehavior: Flickable.StopAtBounds

        // The cursor stays in sight as it moves or the text grows under it
        function follow(r) {
            const top = area.y + r.y, bottom = top + r.height
            if (top < contentY + 12) contentY = Math.max(0, top - 12)
            else if (bottom > contentY + height - 24) contentY = bottom - height + 24
        }

        // A click below the text puts the cursor at its end, as in any editor
        TapHandler { onTapped: { area.forceActiveFocus(); area.cursorPosition = area.length } }

        TextEdit {
            id: area
            x: root.margin; y: root.topMargin
            width: Math.min(root.width - 2 * root.margin, root.maxWidth)
            height: Math.max(implicitHeight, flick.height - 72)
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.Wrap
            selectByMouse: true
            persistentSelection: true
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.body
            // The kit's selection colour, as every app's fields and Tasks' text: a see-through tint of the theme's
            // colour barely showed on some themes (#4093, #4001)
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            cursorDelegate: Rectangle { width: 2; color: root.c.primary; visible: area.cursorVisible }
            onCursorRectangleChanged: flick.follow(cursorRectangle)
            onTextChanged: if (root.dirty && !root.conflicted) autosave.restart()

            Keys.onPressed: e => {
                if (root.keyFilter && root.keyFilter(e)) { e.accepted = true; return }
                if (help.key(e)) { e.accepted = true; return }
                if (TextKeys.key(e, area)) return
                const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                if (e.key === Qt.Key_Escape) root.done()
                // Said in the toast as well: it has mostly saved by itself already, and the bar's "Saved" wouldn't change
                else if (ctrl && e.key === Qt.Key_S) {
                    if (root.conflicted) root.keepMine()
                    else { root.flush(); root.message("Saved", false) }
                }
                else return
                e.accepted = true
            }
        }
    }

    Loader { anchors.fill: parent; active: root.overlay !== null && root.open; sourceComponent: root.overlay }

    // Over a selection: heading, bold, italic, code, link, lists and quote
    MarkdownFormatBar { c: root.c; area: area; flick: flick; help: help }
}
