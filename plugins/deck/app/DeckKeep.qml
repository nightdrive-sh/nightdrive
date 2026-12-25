import QtQuick
import Quickshell
import qs.kit

// Where Deck's window is, kept over a restart, an update and a crash (the kit's AppPlace, #5905), and over Quickshell's
// reload on save (#4178): the section, the views opened in it (an artist, an album, with what they read) and the row
// picked in each, the sidebar as shown, the search with its words, results and the keys in it, and the list's scroll.
// After the user closed the window only the section stays. The music plays on in `deck serve` either way. A Scope
// beside the window: a reload reaches a PersistentProperties there, not inside a window.
Scope {
    id: root
    required property var win             // shell.qml's window

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.win.list
        ids: root.win.page.rows.map((r, i) => r.title + " " + i)     // a song may be there twice
        of: root.win.nav.section + "/" + root.win.nav.stack.length + "/" + root.win.searchField.text
    }

    AppPlace {
        id: place
        name: "deck"
        rest: ({ section: root.win.nav.section })
        state: {
            const w = root.win, n = w.nav, f = w.searchField
            return {
                section: n.section, stack: n.stack, cursors: n.cursors, cursor: n.cursor, sidebar: n.sidebarChoice,
                query: f.text, inField: f.focus, fieldCursor: f.cursorPosition, results: w.deck.results,
                scroll: scroll.place
            }
        }
        onLoaded: k => {
            if (!k) return
            const w = root.win, n = w.nav
            n.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            n.section = k.section || "shelf"
            n.cursors = k.cursors || []
            n.cursor = k.cursor || 0
            n.stack = k.stack && k.stack.length ? k.stack : [{ kind: n.section }]
            w.searchField.text = k.query || ""
            // Not one that was still being asked for, or couldn't be: it is asked again
            if (k.results && !k.results.error && k.results.query === (k.query || "").trim()) w.deck.results = k.results
            else if (n.section === "search" && k.query) w.deck.search()
            n.readAgain()
            // The rows come from the views above as they are read (the shelf's files): the scroll holds until then
            scroll.resume(k.scroll)
            Qt.callLater(() => {
                const l = w.list
                l.currentIndex = Math.max(0, Math.min(n.cursor, l.count - 1))
                scroll.resume(k.scroll)         // the pick took the list to itself
                if (k.inField) { w.searchField.forceActiveFocus(); w.searchField.cursorPosition = Math.min(k.fieldCursor || 0, w.searchField.text.length) }
                else l.forceActiveFocus()
            })
        }
    }
}
