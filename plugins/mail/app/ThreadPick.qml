import QtQuick
import "notes.js" as Notes
import "order.js" as Order

// The message or note the keys are on in the open thread, and what they do to it (#5670): w and b go through them, i
// writes a note under the message (without one selected, under the newest, which r answers too), ⏎ edits a note and d
// deletes it. Nothing is selected until w, b or a menu does, and Esc lets go, so the keys of the list and of the message
// window do what they did. Apart from ListKeys.qml, as both windows ask it first.
QtObject {
    id: pick
    required property var thread        // Thread.qml
    required property var app
    readonly property var book: app.notes

    property string message: ""
    property string note: ""
    function on(m, n) { return message !== "" && message === m && note === (n || "") }
    function clear() { message = ""; note = "" }
    // The thread was read again, or a note deleted (here, or by a sync): on what is still there
    function settle() {
        if (message !== "" && !thread.messages.some(m => m.id === message)) clear()
        else if (note !== "" && !book.of(message).some(n => n.id === note)) note = ""
    }
    readonly property Connections kept: Connections { target: pick.book; function onChanged() { pick.settle() } }

    function step(d) {
        const s = Notes.stops(thread.messages, m => book.of(m))
        if (!s.length) return
        const i = s.findIndex(x => on(x.message, x.note))
        const to = s[i < 0 ? (d > 0 ? 0 : s.length - 1) : Math.max(0, Math.min(s.length - 1, i + d))]
        message = to.message; note = to.note
        thread.reveal(thread.placeOf(message, note))
    }
    // The field for a new note under message m (the selected one, else the newest), or for the note n
    function write(m, n) {
        // One begun already goes on, though a newer message has come under it since
        const begun = m || message ? null : thread.messages.find(x => book.writing(x.id, ""))
        const id = m || message || (begun || thread.messages[Order.newest(thread.messages)] || {}).id
        const msg = thread.messages.find(x => x.id === id)
        if (!msg || msg.draft) { app.say(thread.messages.length ? "A draft can't have a note" : "Open a message first"); return }
        book.begin(id, n || "")
        thread.askNote(book.key(id, n || ""))
    }
    function remove(n) { note = ""; book.remove(n) }

    // True when the key was one of these. A d held down after the note has gone would go on to trash the thread: its
    // repeats are taken until it is let go
    property bool held: false
    function pressed(e) {
        const k = e.key, ctrl = !!(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))
        const plain = !ctrl && !(e.modifiers & (Qt.ShiftModifier | Qt.AltModifier))
        const del = plain && (k === Qt.Key_D || k === Qt.Key_Delete) || k === Qt.Key_Backspace && (plain || ctrl && !(e.modifiers & Qt.ShiftModifier))
        if (held && e.isAutoRepeat) return true
        held = false
        if (plain && k === Qt.Key_W) step(1)
        else if (plain && k === Qt.Key_B) step(-1)
        else if (plain && k === Qt.Key_I) write()
        else if (k === Qt.Key_Escape && message !== "") clear()
        else if (note === "") return false
        else if (plain && (k === Qt.Key_Return || k === Qt.Key_Enter)) write(message, note)
        else if (del) { held = true; if (!e.isAutoRepeat) remove(note) }
        else return false
        return true
    }
}
