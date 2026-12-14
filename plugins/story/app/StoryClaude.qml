import QtQuick
import qs.kit

// The story's own Claude on the right of the window (#4117): the kit's ClaudeChat over `story chat` (lib/chat.py). One
// conversation per story; it works in the story's folder and knows its overview and characters from the story's
// .claude/CLAUDE.md.
ClaudeChat {
    required property var store
    command: store.command
    failure: "That didn't work: story log says why."
    canArgs: ["chat", "can"]
    watches: true                       // the button says it when Claude asks while the pane is hidden
    chat: can && store.project ? ["-p", store.project, "chat"] : []
    where: store.path
    emptyTitle: store.project ? "Ask Claude about " + store.project : "No story open"
    emptyText: store.project ? "It reads the overview and the characters before it answers: who someone is, "
                               + "what fits the story. It writes only when you ask." : ""
    startHint: "Ask about the story…"
}
