.pragma library

// The keys at the foot of Ask Claude's card (AskClaudePanel's footer), and of a window's (#4502). Only what is at hand
// and not said elsewhere: the demo's card has no row of keys (#5488), the answer's "Type to go on · Esc closes" says how
// to go on, and the rest (⌘H, ⌘O, ⌘N, ⌘Enter, ⌘,) is in docs/claude.md's table; a window's are on its ⌃? sheet.
// Shift+Enter (a new line) and Esc (close) aren't listed: what text fields do. Claude's card has its keys on its buttons.
// ⌘Enter is Hyprland's key, not the field's: over Ask Claude it comes over IPC (askClaude key in Launcher.qml) and goes
// on with the conversation in a terminal (AskClaudeLevels.terminal), as ⌘Enter on the launcher's Ask Claude row does
// (#1980); it is listed only under a conversation while the tools are missing, when it is the way on.

var TERMINAL = "Cmd+Enter: open in terminal"
var BROWSE = "Enter: open  ·  Up+Down: move  ·  Esc: back"   // the history (AskClaudeHistory, #3713)
var PICK = "Enter: choose  ·  Up+Down: move  ·  Esc: back"   // in a new conversation's start (AskClaudeStart, #4945)
var STOP = "Ctrl+C: stop"

// p: { listenOnly, browsing, needs (what is missing, AskClaudeReady: its keys are on its buttons), windowed, card (a
// confirmation in the conversation), busy, copy (the copy key's text, or ""), picking (the keys are in the start's
// suggestions and requests) }. The copy key last, so the main key stays at the right edge
function footer(p) {
    if (p.listenOnly) return ""
    if (p.browsing) return BROWSE
    if (p.picking) return PICK
    // Claude Code in a terminal does without the tools
    if (p.needs) return p.needs === "tools" && !p.windowed ? TERMINAL : ""
    return [p.busy && !p.card ? STOP : "", p.copy].filter(k => k !== "").join("  ·  ")
}
