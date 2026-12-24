import QtQuick
import Quickshell
import qs.kit

// Where Reader is, kept over a restart, an update and a crash (the kit's AppPlace, #5904): the source picked, the Feeds
// page, the list's story and scroll, the article with the line its page opens with, the book or magazine (LibraryStore
// keeps its page) and the shelf. After the user closed the window only the sidebar's row stays, its list at the top.
// The stories are read first, and the library where it is needed; until then the kept place waits (kept).
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var front
    required property var article
    required property var feedsView
    required property var shelf
    required property var store
    required property var library
    property var kept: null

    function close() { place.close() }
    function leave() { place.leave() }

    AppPlace {
        id: place
        name: "reader"
        wait: true
        rest: ({ source: root.win.sourceKey, feeds: root.win.feedsPage })
        state: {
            const w = root.win, st = w.stories[root.front.current]
            return {
                source: w.sourceKey, sidebar: w.sidebarChoice,
                feeds: w.feedsPage, fromFeeds: w.fromFeeds, feed: root.feedsView.currentId, feedsY: root.feedsView.list.contentY - root.feedsView.list.originY,
                story: st ? st.id : "", row: root.front.current, top: root.front.listTop(),
                pane: root.front.split ? root.front.preview.place() : null,
                read: Object.keys(w.readNow),       // New keeps them, dimmed: without them its rows would move
                open: w.reading ? w.reading.id : "", at: w.reading ? root.article.place() : null,
                book: w.book ? w.book.id : "",
                shelf: w.shelving && w.shelf[root.shelf.current] ? w.shelf[root.shelf.current].id : "", shelfY: root.shelf.scrolled
            }
        }
        onLoaded: k => {
            if (k && k.source) { root.kept = k; root.putBack() }
            else place.done()
        }
    }

    // The user went somewhere before it was back: that is where they are
    function drop() { if (kept) { kept = null; place.done() } }

    property bool noLibrary: false
    Connections {
        target: root.library
        function onLoadedChanged() { root.putBack() }
        function onScanFailed() { root.noLibrary = true; root.putBack() }
    }
    // Also after each view of the stories (shell.qml), until it is back. What is gone meanwhile leaves its list, and a
    // feed that is gone leaves New
    function putBack() {
        const k = kept, w = win
        if (!k || !store.loaded) return
        if ((k.book || k.source === "books" || k.source === "magazines") && !library.loaded && !noLibrary) return
        kept = null
        const read = {}
        for (const id of k.read || []) read[id] = true
        w.readNow = read
        if (typeof k.sidebar === "boolean") w.sidebarChoice = k.sidebar
        const at = w.sourceOf(k.source)
        w.source = Math.max(0, at)
        w.filter()
        if (at < 0 || !k.story) front.first()
        else front.resume(k.story, k.row || 0, k.top, k.pane)
        if (k.shelf) shelf.resume(k.shelf, k.shelfY || 0)
        if (k.feeds) { w.openFeeds(); feedsView.resume(k.feed || "", k.feedsY || 0) }
        else if (k.fromFeeds && at >= 0) w.fromFeeds = true
        const st = k.open ? store.items.find(s => s.id === k.open) : null
        const b = k.book ? library.book(k.book) : null
        if (st) w.reopen(st, k.at, k.row || 0)
        else if (b) w.openBook(b)
        w.refocus()
        place.done()
    }
}
