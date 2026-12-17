.pragma library

// Ask Claude's Try suggestions (AskClaudeStart.qml, #4945): what a new conversation offers above its field, so it
// isn't an empty box and what Claude can do here is on view. Each needs the plugin whose tools it uses (Plugins.has);
// "capture" is About this window: a screenshot of the window behind (hypr/scripts/send-capture --shot, its selection
// and clipboard in the piece's menu; Hyper Space's offer is the selection or the clipboard's picture), on every desktop.
// label: the chip's words; ask: what is sent (the label alone often says too little); keys: a key that does the same.

var MAX = 4

var ALL = [
    { glyph: "scan-text", label: "About this window", capture: true },   // not Hyper Space's offer: that one takes the selection
    { glyph: "calendar", label: "What's on today?", ask: "What's on my calendar today?", needs: "calendar" },
    { glyph: "list-checks", label: "What's due today?", ask: "Which of my tasks are due today?", needs: "tasks" },
    { glyph: "mail", label: "Unread mail from today", ask: "What unread mail did I get today?", needs: "mail" },
    { glyph: "music", label: "Play something calm", ask: "Play something calm", needs: "deck" },
    { glyph: "hard-drive", label: "What takes my disk space?", ask: "What takes the most space on my disk?", needs: "disk-usage" }
]

// The suggestions this desktop can do, at most MAX. has(id): whether a plugin is installed
function list(has) {
    return ALL.filter(function (s) { return !s.needs || has(s.needs) }).slice(0, MAX)
}
