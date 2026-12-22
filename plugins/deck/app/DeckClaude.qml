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
    // What its question's buttons and its field leave alone would act on the music behind (d takes a song out): only ?,
    // / and the ⌘ keys go on to the window's
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Question || e.key === Qt.Key_Slash || e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) { e.accepted = false; return }
        win.sheet.pressed(e)            // any key closes the key sheet
        e.accepted = true
    }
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
    // A Curated list the conversation wrote (lib/curate.py's told, #5471), by its created time: the list there now
    // shows its albums and the first artists, with the first album's cover; one replaced since is no longer here
    itemLook: ref => {
        if (!win.lib.curatedLoaded) return undefined
        const lib = win.lib
        if (ref !== "curated:" + lib.curatedCreated || !lib.curated.length) return null
        const artists = lib.curated.map(a => a.artist).filter((a, i, all) => all.indexOf(a) === i)
        return { name: "Curated list", glyph: "sparkles", picture: win.covers.cover(lib.curated[0].uri),
                 facts: [lib.curated.length + " albums", artists.slice(0, 3).join(", ") + (artists.length > 3 ? "…" : "")] }
    }
    onOpenItem: ref => win.nav.pickSection("curated")
    startHint: win.setup.hasNotes ? "More like what's in the queue…" : "My favourites: Slowdive, Talk Talk, Broadcast…"
}
