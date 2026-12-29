import QtQuick
import qs.kit

// The mouse's back and forward buttons and two fingers sideways (#5461, the kit's AppMouseNav): back does what Esc does where the window is,
// forward goes again to where back came from. Reader keeps no history, so forward remembers only the last step back,
// and only while the window is still where that step left it: anything else opened meanwhile drops it. Over pages that turn sideways the fingers turn them instead (PageSwipe).
AppMouseNav {
    id: nav
    required property var app       // shell.qml's window
    required property var epub      // BookView
    required property var pdf       // PdfView
    required property var shelf     // LibraryStore

    property var ahead: null        // { at: where back left the window, go: the step forward again }

    // Where the window is, as a word to compare: the Feeds page, a story, a book, or a source's front page or shelf
    function place() {
        if (app.feedsPage) return "feeds"
        if (app.reading) return "story:" + app.reading.id
        if (app.book) return "book:" + app.book.id
        return "source:" + app.sourceKey + (app.fromFeeds ? ":fromFeeds" : "")
    }

    canBack: !!(app.reading || app.book || app.feedsPage || app.fromFeeds)
    canForward: !!ahead && ahead.at === place()

    onBack: {
        let go = null
        if (app.reading) {
            const id = app.reading.id
            go = () => { const i = app.stories.findIndex(s => s.id === id); if (i >= 0) app.open(i) }
            app.closeAll()
        } else if (app.book) {
            const b = app.book
            go = () => app.openBook(shelf.book(b.id) || b)
            if (b.format === "pdf") pdf.close(); else epub.close()   // as Esc: its place kept first
        } else if (app.feedsPage) {
            go = () => app.openFeeds()
            app.leaveFeeds()
        } else if (app.fromFeeds) {
            const key = app.sourceKey
            go = () => app.openFeed(key)
            app.openFeeds()
        }
        ahead = go ? { at: place(), go: go } : null
    }
    onForward: {
        const a = ahead
        ahead = null
        if (a && a.at === place()) a.go()
    }
}
