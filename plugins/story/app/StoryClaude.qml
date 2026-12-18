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

    // A draft its Claude wrote, a card in the conversation (#5471): its title, the file and line it is at and how long;
    // a click shows it there (shell.qml's onOpenItem, as a draft's id in a reply). Accepted or rejected, it is a draft
    // no more: null, "No longer here". Before the drafts are read, its title alone
    itemLook: ref => {
        if (!store.draftsRead) return undefined
        const d = store.drafts.find(x => x.id === ref)
        if (!d) return null
        const file = d.file.slice(d.file.lastIndexOf("/") + 1).replace(/\.md$/, "")
        return { name: d.title || "Draft " + d.id, glyph: "pen-line",
                 facts: [file + ", line " + d.line, d.lines === 1 ? "1 line" : d.lines + " lines"] }
    }
}
