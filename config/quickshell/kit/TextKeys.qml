pragma Singleton
import QtQuick
import Quickshell
import "Words.js" as Words

// ⌥ word keys in the apps' text fields, as on macOS (#3725): ⌥← ⌥→ move by word, ⌥⇧← ⌥⇧→ select by word, ⌥⌫ ⌥⌦
// delete a word. Qt's TextInput and TextEdit move by word only with Ctrl on Linux, and Alt + an arrow does nothing in
// them; ⌥ comes to Nightdrive's windows as Alt (hypr/option-keys.lua), so every field hands its presses here first:
//   Keys.onPressed: e => { if (TextKeys.key(e, this)) return; … the field's own keys }
// The words are the launcher's (Words.js): past spaces and punctuation, then the word. ⌥⌫ with the Mac Keyboard
// Shortcuts plugin comes as Ctrl+⌫ (keyd), which Qt deletes a word with itself.
// ⌘⌫ ⌘⌦ delete to the line's start and end (#4806). They come to Nightdrive's windows as Meta+Backspace, from keyd
// (plugins/keyd/app.conf) and from Hyprland (bindings.lua) alike, as the apps' lists read the same key as "to the
// trash". So a field takes them here, whole, even with nothing to delete: a TextEdit ignores Meta+Backspace and would
// pass it on to the list's keys, which would trash the picked row while the user edits a text.
// A window's Shortcut on ⌘⌫ fires before the field's own keys, and one on Ctrl+Backspace would take ⌥⌫ with it: it is
// enabled only while no field has the keys, `enabled: !TextKeys.typing(someItem.Window.activeFocusItem)` (#5091).
Singleton {
    // Takes the key (accepted, true) when it is one of these, in a TextInput or TextEdit
    function key(e, field) {
        const mods = e.modifiers & (Qt.AltModifier | Qt.ControlModifier | Qt.MetaModifier)
        const k = e.key
        if (mods === Qt.MetaModifier && (k === Qt.Key_Backspace || k === Qt.Key_Delete)) {
            if (!field.readOnly) removeLine(field, k === Qt.Key_Backspace ? -1 : 1)
            e.accepted = true
            return true
        }
        if (mods !== Qt.AltModifier) return false
        if (k === Qt.Key_Left || k === Qt.Key_Right) move(field, k === Qt.Key_Left ? -1 : 1, (e.modifiers & Qt.ShiftModifier) !== 0)
        else if ((k === Qt.Key_Backspace || k === Qt.Key_Delete) && !field.readOnly) remove(field, k === Qt.Key_Backspace ? -1 : 1)
        else return false
        e.accepted = true
        return true
    }

    // Whether the item with the keys is a field being written in (one to read alone deletes nothing)
    function typing(item) { return !!item && typeof item.cursorPosition === "number" && item.readOnly === false }

    // Where the cursor goes by a word: a hidden password's words aren't shown, so it goes to the end, as macOS does
    function target(field, dir) {
        if (field.echoMode !== undefined && field.echoMode !== TextInput.Normal) return dir < 0 ? 0 : field.length
        // getText, not text: a rich TextEdit's text is HTML, whose places aren't the cursor's
        return Words.pos(field.getText(0, field.length), field.cursorPosition, dir)
    }

    // ⇧ extends the selection from its other end (moveCursorSelection keeps the end the cursor isn't at)
    function move(field, dir, extend) {
        const to = target(field, dir)
        if (extend) { field.moveCursorSelection(to); return }
        field.deselect()
        field.cursorPosition = to
    }

    // A selection goes as a whole, else the line's text before (⌘⌫) or after (⌘⌦) the cursor
    function removeLine(field, dir) {
        if (field.selectedText !== "") { field.remove(field.selectionStart, field.selectionEnd); return }
        const at = field.cursorPosition, to = Words.lineEdge(field.getText(0, field.length), at, dir)
        if (to !== at) field.remove(Math.min(at, to), Math.max(at, to))
    }

    // A selection goes as a whole, else the word before (⌫) or after (⌦) the cursor
    function remove(field, dir) {
        if (field.selectedText !== "") { field.remove(field.selectionStart, field.selectionEnd); return }
        const at = field.cursorPosition, to = target(field, dir)
        if (to !== at) field.remove(Math.min(at, to), Math.max(at, to))
    }
}
