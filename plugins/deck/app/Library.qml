import QtQuick
import Quickshell.Io
import qs.kit

// Deck's own files, read and watched: the shelf, Curated, what you have listened to and played lately, and the genres
// for the radio with your favourites. Its own file so the views and the actions share one copy of them, and what is
// worked out from them (the shelf's artists, which albums are where) is worked out once.
Item {
    id: root
    required property var win

    property var shelf: []
    property var curated: []
    FileView {
        path: root.win.home + "/.config/deck/shelf.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.shelf = JSON.parse(text()) } catch (e) { root.shelf = [] } }
    }
    FileView {
        path: root.win.home + "/.config/deck/curated.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.curated = JSON.parse(text()).albums || [] } catch (e) { root.curated = [] } }
    }
    // What you have listened to in Deck: a track halfway counts, an album with half its tracks is listened
    property var listened: ({})
    FileView {
        path: root.win.home + "/.local/state/deck/listened.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.listened = JSON.parse(text()) } catch (e) { root.listened = {} } }
    }
    // What you have played lately, album by album, newest first (Deck keeps 30 days)
    property var history: []
    FileView {
        path: root.win.home + "/.local/state/deck/history.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.history = JSON.parse(text()) } catch (e) { root.history = [] } }
    }
    // When, as the other apps' lists say it (the kit's Regional, Settings › Region): the time today, Yesterday, the
    // weekday this week, then the day (28.10., 10/28 in the US)
    function when(at) { return Regional.relative(new Date(at * 1000)) }
    function heard(uri) {
        const l = listened[uri]
        if (!l) return ""
        if (l.listened) return "Listened"
        return l.played && l.played.length && l.tracks ? l.played.length + " of " + l.tracks : ""
    }
    readonly property var curatedUris: {
        const s = {}
        for (const a of curated) s[a.uri] = true
        return s
    }

    // Genres for the radio: Deck's catalog and your own (`deck genre list`, once), favourites first as on Deck's home
    property var genres: []
    property var favorites: []
    // Deck keeps the names in lowercase; here each word starts with a capital, as the window's other titles (Indie Rock)
    function genreName(name) { return name.replace(/(^|[\s-])(\S)/g, (m, sep, ch) => sep + ch.toUpperCase()) }
    function loadGenres() { win.deck.run(["genre", "list"], text => genres = JSON.parse(text).map(g => ({ id: g.id, name: genreName(g.name) })), err => {}) }
    FileView {
        path: root.win.home + "/.config/deck/genres.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.favorites = JSON.parse(text()).favorites || [] } catch (e) { root.favorites = [] } }
        onLoadFailed: root.favorites = []
    }
    readonly property var genreRows: {
        const fav = favorites.map(id => genres.find(g => g.id === id)).filter(g => g)
        return fav.concat(genres.filter(g => favorites.indexOf(g.id) < 0))
    }

    // Christmas: songs Claude picked (`deck christmas --json`, compiled into Deck), a section of its own only in the
    // season Deck says (mid-November to Epiphany). Asked again every few hours, so the section comes and goes by itself
    // in a window left open; a Deck without the command has no Christmas.
    property var christmas: []
    property bool christmasSeason: false
    function loadChristmas() {
        win.deck.run(["christmas", "--json"], text => {
            const j = JSON.parse(text)
            christmas = j.tracks
            christmasSeason = j.season
        }, err => christmasSeason = false)
    }
    Component.onCompleted: { loadGenres(); loadChristmas() }
    Timer { interval: 3 * 3600 * 1000; repeat: true; running: true; onTriggered: root.loadChristmas() }

    readonly property var shelfUris: {
        const s = {}
        for (const a of shelf) s[a.uri] = true
        return s
    }
    // Sorted as Deck sorts them: a leading "The" and accents aside
    function sortName(name) { return name.replace(/^the\s+/i, "") }
    readonly property var shelfArtists: {
        const by = {}
        for (const a of shelf) {
            const id = a.artist_id || a.artist
            if (!by[id]) by[id] = { id: a.artist_id, name: a.artist, albums: 0 }
            by[id].albums++
        }
        return Object.values(by).sort((x, y) => sortName(x.name).localeCompare(sortName(y.name), undefined, { sensitivity: "base" }))
    }
}
