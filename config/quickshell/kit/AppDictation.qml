import QtQuick
import Quickshell.Io

// Where dictation goes in this app's window when no text field has the keys (#4221). Dictation types into the window
// in front (wtype, Companion's paste), and in a list the words were keys or nothing. Just before it types,
// hypr/scripts/dictate (`dictate field`) calls `qs ipc --pid <the window's> call dictation focus`; this asks the window
// in front for its field and gives that field the keys, so the words land there. Nothing is sent: Enter stays the
// user's.
//
// It also tells dictation what is before the cursor in the field that has the keys (`dictation before`), so words
// dictated in the middle of a sentence get a leading space and a lower-case first letter (hypr/scripts/dictate-context,
// #3813): Wayland gives no other program a window's text.
//
// One in a window of the app, anywhere inside it (it reads its window's focus). The main window's has `ipc: true` and
// lists the others (an app's second windows) in `more`, as only one IpcHandler per target may answer.
Item {
    id: root
    // The window's own pick: gives its field the keys and returns its name ("pm", "task"), or "" for none here (a
    // menu open, no field on this page). Called only while no text field has the keys.
    property var pick: null
    property bool ipc: false
    property var more: []                   // other windows' AppDictation, asked when theirs is in front

    readonly property bool inFront: Window.active
    // A text field taking typing has the keys: the words go there as they always have. Only one in sight: a page left
    // without Esc (a click, IPC) keeps the keys in its hidden field, where the words went unseen
    function typing() {
        const f = Window.activeFocusItem
        return !!f && f.visible && f.readOnly === false && typeof f.cursorPosition === "number"
    }
    // "typing", the field given the keys, or "" (the window not in front, or no field for it)
    function answer() {
        if (typing()) return "typing"
        return pick ? pick() || "" : ""
    }

    // The field's text before the cursor (or the selection, which the words replace), its last 80 characters; null
    // when no field has the keys
    function textBefore() {
        if (!typing()) return null
        const f = Window.activeFocusItem
        if (f.echoMode !== undefined && f.echoMode !== TextInput.Normal) return null      // a password's never sent
        const end = typeof f.selectionStart === "number" ? Math.min(f.selectionStart, f.cursorPosition) : f.cursorPosition
        return f.getText ? f.getText(Math.max(0, end - 80), end) : null
    }

    IpcHandler {
        target: "dictation"
        enabled: root.ipc
        function focus(): string {
            const w = [root].concat(root.more || []).find(d => d && d.inFront)
            return w ? w.answer() : ""
        }
        // ">" and the text before the cursor (">" alone at a field's start), or "" with no field in use
        function before(): string {
            const w = [root].concat(root.more || []).find(d => d && d.inFront)
            const t = w ? w.textBefore() : null
            return t === null ? "" : ">" + t
        }
    }
}
