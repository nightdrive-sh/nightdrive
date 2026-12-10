.pragma library

// The keys under Ask Claude's field (AskClaudePanel's footer), the toast's and a window's (#4502). Shift+Enter (a new
// line) and Esc (close) aren't listed: what text fields and toasts do. Claude's card has its keys on its buttons.
// ⌘Enter is Hyprland's key, not the field's (so it never sends or adds a line): over the toast it comes over IPC
// (askClaude key in Launcher.qml) and goes on with the conversation in a terminal (AskClaudeLevels.terminal), as ⌘Enter
// on the launcher's Ask Claude row does (#1980); without one yet, what was written is a new session's prompt. A window
// has neither it nor the history, nor a new chat: it is one conversation; its own keys are on ⌃? (AskClaudeWindow), unlisted.

var TERMINAL = "Cmd+Enter: open in terminal"
var HISTORY = "Cmd+H: history"                 // earlier conversations, in the card (#3713): first in the row
var WINDOW = "Cmd+O: open in window"           // the conversation into a window of its own (#4502)
var BROWSE = "Enter: open  ·  Up+Down: move  ·  Esc: back"
var PICK = "Enter: choose  ·  Up+Down: move  ·  Esc: back"   // in a new conversation's start (AskClaudeStart, #4945)

// p: { listenOnly, browsing, needs (what is missing, AskClaudeReady: its keys are on its buttons), windowed, card (a confirmation in the conversation), busy, talked (it has entries),
// copy (the copy key's text, or ""), picking (the keys are in the start's suggestions and requests), up (what ↑ in the
// empty field reaches there: "recent", "suggestions" or "") }. The copy key last, so the main key stays at the right edge
function footer(p) {
    if (p.listenOnly) return ""
    if (p.browsing) return BROWSE
    if (p.picking) return PICK
    // Claude Code in a terminal does without the tools
    if (p.needs) return p.needs === "tools" && !p.windowed ? TERMINAL : ""
    // A window lists only what is at hand now: its ⌃? sheet is there all the same (a line of its own was too much, Jari)
    if (p.windowed) return [p.busy && !p.card ? "Ctrl+C: stop" : "", p.copy].filter(k => k !== "").join("  ·  ")
    var main = p.card ? "" : p.busy ? "Ctrl+C: stop  ·  " + WINDOW + "  ·  " + TERMINAL
             : p.talked ? WINDOW + "  ·  " + TERMINAL + "  ·  Cmd+N: new chat" : TERMINAL
    return [HISTORY, main, p.up ? "Up: " + p.up : "", p.copy].filter(k => k !== "").join("  ·  ")
}
