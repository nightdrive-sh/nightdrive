import QtQuick
import Quickshell
import qs.kit

// Claude beside the music (#5215): the kit's ClaudeChat over `deck-window chat` (lib/deck_chat.py), one conversation for
// Deck. It keeps the user's taste in taste.md (what they paste or tell, which Curated reads), makes a Curated list on
// request, a themed one too, through Deck's own `deck curate submit`, and adds to the queue. What it changes comes to the
// window as any change from outside: Curated's and the queue's files (Library, Player), taste.md (CurateSetup).
ClaudeChat {
    id: pane
    required property var win
    command: [Quickshell.shellDir + "/../bin/deck-window"]
    failure: "That didn't work: deck-window log says why."
    canArgs: ["chat", "can"]
    chat: can ? ["chat"] : []
    where: "deck"
    watches: true
    // Titles and reasons come from Spotify and earlier lists: no link in a reply is followed
    refsOnly: true
    emptyTitle: "Your music, with Claude"
    emptyText: "Paste or tell the bands and albums you love: Claude keeps them in taste.md, which Curated reads. Ask for a "
               + "new Curated list or a themed one, or more like what's in the queue. It only adds to the queue, and a "
               + "change can be undone from its notification."
    startHint: win.setup.hasNotes ? "More like what's in the queue…" : "My favourites: Slowdive, Talk Talk, Broadcast…"
}
