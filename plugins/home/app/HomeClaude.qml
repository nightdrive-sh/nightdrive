import QtQuick
import qs.kit

// Claude beside the pages it arranges (#5070): the kit's ClaudeChat over `nighthome chat` (lib/layout_chat.py), one
// conversation for all the pages. What it changes comes to the window as any change from outside it (Store.file).
ClaudeChat {
    id: pane
    required property var store
    property var room: null                 // the page on show: "here" in what is written means it (home_layout's showing)
    command: [store.cmd]
    failure: "That didn't work: nighthome log says why."
    canArgs: ["chat", "can"]
    chat: can ? ["chat"] : []
    where: "pages"
    watches: true
    sayWith: room ? ["--room=" + room.id] : []
    emptyTitle: "Arrange the pages with Claude"
    emptyText: "Say what should be where. You see it at once, and ⌘Z takes it back. It switches nothing."
    startHint: "Every room as a group in the sidebar…"
}
