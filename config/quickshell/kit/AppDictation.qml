import QtQuick
import Quickshell.Io

// Where dictation goes in this app's window when no text field has the keys (#4221). Dictation types into the window
// in front (wtype, Companion's paste), and in a list the words were keys or nothing. Just before it types,
// hypr/scripts/dictate (`dictate field`) calls `qs ipc --pid <the window's> call dictation focus`; this asks the window
// in front for its field and gives that field the keys, so the words land there. Nothing is sent: Enter stays the
// user's.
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

    IpcHandler {
        target: "dictation"
        enabled: root.ipc
        function focus(): string {
            const w = [root].concat(root.more || []).find(d => d && d.inFront)
            return w ? w.answer() : ""
        }
    }
}
