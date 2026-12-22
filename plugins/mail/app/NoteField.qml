import QtQuick
import qs
import qs.kit

// Where a note is written or edited (#5670), in its place under the message: Ctrl+⏎ saves, Esc cancels. Its text is
// NoteBook's (open), so the field may go and come back with it: a sync's new message makes the thread's parts anew.
// It takes the keys back then only if it had them (thread.noteKeys).
Column {
    id: root
    required property QtObject c
    required property var book          // NoteBook.qml
    required property var thread        // Thread.qml
    required property string message
    property string note: ""            // the note's id; "": a new one
    readonly property string key: book.key(message, note)
    readonly property string kept: { const o = book.writing(message, note); return o ? o.text : "" }
    spacing: 8

    onKeptChanged: if (area.text !== kept) area.text = kept       // the same note open in another window too
    Component.onCompleted: {
        area.text = kept
        if (thread.noteKeys === key) takeKeys()
    }
    function takeKeys() {
        area.input.forceActiveFocus()
        area.input.cursorPosition = area.input.length
        thread.reveal(root)
    }
    Connections { target: root.thread; function onNoteAsked() { if (root.thread.noteKeys === root.key) root.takeKeys() } }
    // The user put the keys elsewhere: not when the window itself lost them (then no item has them), nor when the field
    // went (then this runs no more). Later, once the window knows who has them
    Connections {
        target: area.input
        function onActiveFocusChanged() {
            if (area.input.activeFocus) root.thread.noteKeys = root.key
            else Qt.callLater(root.elsewhere)
        }
    }
    function elsewhere() {
        const at = root.Window.activeFocusItem
        if (at && at !== area.input && thread.noteKeys === key) thread.noteKeys = ""
    }
    // The field is gone once it is saved or cancelled, so what comes after is the thread's. The keys go back to the
    // window's only if they were still here when the save came through
    function save() {
        const t = thread, had = t.noteKeys === key
        book.save(message, note, () => { if (had) { t.pick.clear(); t.noteDone() } })
    }
    function cancel() { const t = thread; book.cancel(message, note); t.noteDone() }

    AppTextArea {
        id: area
        width: parent.width
        c: root.c
        // As tall as its text, up to a third of the window
        boxHeight: Math.max(74, Math.min(input.implicitHeight + 20, root.thread.height / 3))
        onTextChanged: if (text !== root.kept && root.book.writing(root.message, root.note)) root.book.type(root.message, root.note, text)
        onSave: root.save()
        onEscaped: root.cancel()
    }
    Row {
        spacing: 8
        AppButton { c: root.c; strong: true; label: "Save note"; cap: "Ctrl ⏎"; onClicked: root.save() }
        AppButton { c: root.c; quiet: true; label: "Cancel"; cap: "Esc"; onClicked: root.cancel() }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.width > 420
            text: "Only you see it"; color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
    }
}
