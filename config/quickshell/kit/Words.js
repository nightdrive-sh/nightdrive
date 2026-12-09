.pragma library

// Where ⌥← / ⌥→ moves the cursor in s from pos: past the spaces and punctuation, then past the word (letters of any
// alphabet, digits, _). dir is -1 or 1. The launcher's search field, Ask Claude's field and the apps' (TextKeys) share it.
function pos(s, pos, dir) {
    const isWord = c => c.toLowerCase() !== c.toUpperCase() || /[0-9_]/.test(c)
    const at = i => s.charAt(dir < 0 ? i - 1 : i)
    const inside = i => dir < 0 ? i > 0 : i < s.length
    while (inside(pos) && !isWord(at(pos))) pos += dir
    while (inside(pos) && isWord(at(pos))) pos += dir
    return pos
}

// The start (dir < 0) or end (dir > 0) of the line pos is on in s: where ⌘⌫ and ⌘⌦ delete to (#4806)
function lineEdge(s, pos, dir) {
    if (dir < 0) return pos > 0 ? s.lastIndexOf("\n", pos - 1) + 1 : 0
    const i = s.indexOf("\n", pos)
    return i < 0 ? s.length : i
}

// ⌘⌫ / ⌥⌫ in a text field (TextInput or TextEdit), which Hyprland takes and sends over IPC: the selection, else back to
// the line's start (⌘) or over the word to the cursor's left (⌥), as in macOS
function deleteBack(input, word) {
    if (input.selectedText !== "") { input.remove(input.selectionStart, input.selectionEnd); return }
    const end = input.cursorPosition
    let start = lineEdge(input.text, end, -1)
    if (word) {
        start = end
        while (start > 0 && /\s/.test(input.text[start - 1])) start--
        while (start > 0 && !/\s/.test(input.text[start - 1])) start--
    }
    if (start < end) input.remove(start, end)
}
