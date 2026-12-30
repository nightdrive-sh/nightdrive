pragma Singleton
import QtQuick
import Quickshell
import "RefMark.js" as RefMark

// The one text selected with the mouse in an app's read-only texts (AppText): selecting in another clears the last, so
// there is one selection to copy, as in a browser. The texts never take the keyboard (it stays with the window's keys or
// its field), so the window's key handler copies it: `if (AppSelection.isCopy(e) && AppSelection.copy()) return`.
Singleton {
    property var current: null
    property TextEdit clean: TextEdit { textFormat: TextEdit.RichText }
    readonly property string text: current ? current.selectedText : ""

    function took(t) {
        if (t.selectedText === "") { if (current === t) current = null; return }
        if (current && current !== t) current.deselect()
        current = t
    }
    // False when nothing is selected, so ⌘C can do what it did before (Tasks: the task's number)
    function copy() {
        if (!current || current.selectedText === "") return false
        // Names shown as pills (AppText.refDone, #6369): their # is see-through in the text, and would be pasted so
        if (current.refIds && current.refIds.length) {
            clean.text = RefMark.unmarked(current.getFormattedText(current.selectionStart, current.selectionEnd))
            clean.selectAll()
            clean.copy()
            clean.text = ""
            return true
        }
        current.copy()      // rich text goes as HTML and plain text both, its paragraphs as new lines
        return true
    }
    function clear() { if (current) current.deselect(); current = null }
    // ⌘C: Hyprland sends it as Ctrl+Insert (bindings.lua), some ⌘ keys come as Meta; Ctrl+C as well
    function isCopy(e) {
        return e.matches(StandardKey.Copy) || (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
               && (e.key === Qt.Key_C || e.key === Qt.Key_Insert)
    }
}
