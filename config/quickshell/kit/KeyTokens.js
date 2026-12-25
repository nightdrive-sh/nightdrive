.pragma library
.import "SharedKeys.js" as Shared
// A key event as the key sheets write it (#5668): "j", "⇧g", "⌘n", "↓", "Esc". So AppKeys.qml looks an event up in the shared
// keys' own list, and a key added to a meaning there works in every app on it with no code. Letters are small here, whatever
// the sheet has, and Ctrl is ⌘: Hyprland gives ⌘A to a window as Ctrl+A, so an app can't tell them apart.

const NAMED = {
    [Qt.Key_Up]: "↑", [Qt.Key_Down]: "↓", [Qt.Key_Left]: "←", [Qt.Key_Right]: "→", [Qt.Key_Return]: "⏎", [Qt.Key_Enter]: "⏎",
    [Qt.Key_Escape]: "Esc", [Qt.Key_Tab]: "Tab", [Qt.Key_Backtab]: "Tab", [Qt.Key_Delete]: "Del", [Qt.Key_Backspace]: "⌫",
    [Qt.Key_Home]: "Home", [Qt.Key_End]: "End", [Qt.Key_Space]: "Space", [Qt.Key_PageUp]: "PgUp", [Qt.Key_PageDown]: "PgDn",
    [Qt.Key_F1]: "F1", [Qt.Key_F2]: "F2", [Qt.Key_F5]: "F5", [Qt.Key_F10]: "F10", [Qt.Key_Menu]: "Menu"
}
const QT = { "↑": "Up", "↓": "Down", "←": "Left", "→": "Right", "⏎": "Return", "⌫": "Backspace" }
// Hyprland sends ⌘C and ⌘V as these (hypr/bindings.lua: copy and paste in every app, terminals too), so here they are
// ⌘C and ⌘V. Insert has no other meaning in an app: alone it is dictation's
const SENT = { copy: "Ctrl+Ins", paste: "Shift+Ins" }
const SIGNS = /^(Ctrl|[⌘⇧⌥])\s*/

// Keys a test types in a go (AppTestProbe's type), which go it is, 0 for none: however slowly this machine does them, a g
// waits for its second and a letter for the next of its start (#6018)
var together = 0

// One key as a sheet writes it, in the form token() gives: "Ctrl D" → "⌘d", "⇧G" → "⇧g"
function norm(key) {
    const held = { "⌘": false, "⇧": false, "⌥": false }
    let k = key.trim(), m
    while ((m = SIGNS.exec(k)) && m[0].length < k.length) { held[m[1] === "Ctrl" ? "⌘" : m[1]] = true; k = k.slice(m[0].length) }
    if (k.length === 1) k = k.toLowerCase()
    return Object.keys(held).filter(h => held[h]).join("") + k
}

// The event's key, "" for a modifier on its own or a key with no name here
function token(e) {
    const m = e.modifiers, cmd = !!(m & (Qt.ControlModifier | Qt.MetaModifier)), alt = !!(m & Qt.AltModifier)
    let shift = !!(m & Qt.ShiftModifier), k = NAMED[e.key]
    if (e.key === Qt.Key_Backtab) shift = true
    if (e.key === Qt.Key_Insert) {
        const held = m & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier)
        return held === Qt.ControlModifier ? "⌘c" : held === Qt.ShiftModifier ? "⌘v" : ""
    }
    if (!k) {
        // As typed, so "/" and "?" are themselves on any layout; with ⌘ the text is a control character
        const typed = !cmd && e.text.length === 1 && e.text > " "
        k = typed ? e.text.toLowerCase() : e.key > 0x20 && e.key < 0x7f ? String.fromCharCode(e.key).toLowerCase() : ""
        if (!k) return ""
        if (typed && k === e.text.toUpperCase()) shift = false      // a sign's or digit's Shift is the layout's
    }
    return (cmd ? "⌘" : "") + (shift ? "⇧" : "") + (alt ? "⌥" : "") + k
}

// ⌥ + a letter (å and ä too), which the list has as one key, "⌥ A–Z"
function optionLetter(t) { return t.length === 2 && t[0] === "⌥" && t[1].toLowerCase() !== t[1].toUpperCase() }

// A shared entry's keys one by one: "Ctrl ↑ ↓" → ⌘↑ ⌘↓, "1–9" → 1 … 9. "⌥ A–Z" is owner()'s, not a key of its own
function keysOf(id) {
    const out = []
    for (const alt of Shared.entry(id).keys.split(/\s{2,}/)) {
        let held = ""
        for (const w of alt.split(" ")) {
            if (w === "Ctrl") held = "⌘"
            else if (w === "⌥") held = w
            else if (w === "A–Z") continue
            else if (w === "1–9") for (let i = 1; i <= 9; i++) out.push(String(i))
            else out.push(norm(held + w))
        }
    }
    return out
}
const OWNER = {}
for (const k of Shared.keys) for (const t of keysOf(k.id)) OWNER[t] = k.id

// The shared meaning of a key, or undefined
function owner(t) { return OWNER[t] || (optionLetter(t) ? "jump" : undefined) }

// Whether the list lets app give this shared key to something else
function excepted(app, t) {
    return Shared.exceptionsOf(app).some(x => x.key === "1–9" ? /^[1-9]$/.test(t) : x.key === "⌥A–Z" ? optionLetter(t) : norm(x.key) === t)
}

// The entry's ⌘ keys as a Shortcut's sequences, both as Ctrl and as Meta, and as Hyprland sends them
function sequences(id) {
    const out = []
    for (const t of keysOf(id)) {
        const m = /^⌘(⇧?)(.+)$/.exec(t)
        if (m) for (const cmd of ["Ctrl+", "Meta+"]) out.push(cmd + (m[1] ? "Shift+" : "") + (QT[m[2]] || m[2].toUpperCase()))
    }
    if (SENT[id]) out.push(SENT[id])
    return out
}

function known(id) { return Shared.entry(id) !== null }
