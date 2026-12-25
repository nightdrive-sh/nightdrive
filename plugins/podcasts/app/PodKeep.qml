import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// Where Podcasts is, kept over a restart, an update and a crash (the kit's AppPlace, #5906), and over Quickshell's reload
// on save: the page with the way back, the row picked and the scroll, the search and For you with what they brought, and
// Now playing. After the user closed the window only the sidebar's row stays, its list at the top. How far an episode is
// isn't here: the player saves that itself. Only a reload plays on, and asks Claude again what was still being asked.
// The shelf is read first, so a page of a podcast subscribed to comes from the files.
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var store
    required property var places
    required property var search            // SearchPage
    required property var forYou            // ForYouPage
    required property var suggest
    required property var player
    required property var list              // EpisodeList
    required property var page              // EpisodePage
    property var kept: null
    readonly property bool live: place.live                // all is back

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.win.finder ? root.win.finder.list : root.win.view === "episode" ? root.page : root.list
        ids: root.win.view === "episode" ? null : root.win.rows.map(r => r.id)
        of: root.win.view + " " + (root.places.episode || root.places.podcast || { id: "" }).id
        // As the kit's own, but over the first row, a podcast's head there, by the distance from the top
        function now() {
            const v = view, y = v.contentY
            const i = !ids || !v.count ? -1 : Math.max(v.indexAt(v.width / 2, y), v.indexAt(v.width / 2, y + v.spacing + 1))
            const row = i >= 0 ? v.itemAtIndex(i) : null
            return row && ids[i] !== undefined ? { id: ids[i], dy: Math.round(y - row.y), row: i } : { y: Math.round(y - v.originY) }
        }
    }

    AppPlace {
        id: place
        name: "podcasts"
        wait: true
        readonly property var bottom: root.places.trail.length ? root.places.trail[0] : root.places
        rest: ({ here: { view: bottom.view, podcast: bottom.view === "podcast" ? bottom.podcast : null } })
        state: {
            const s = root.store, a = root.suggest
            return {
                here: root.places.here(), trail: root.places.trail, words: root.search.field.text,
                found: s.found && !s.trouble && s.foundFor ? { words: s.foundFor, rows: s.found } : null,
                suggested: a.asked ? { said: a.said, rows: a.rows, asked: true, trouble: a.trouble } : null,
                now: root.win.nowOpen, scroll: scroll.place
            }
        }
        more: ({ asking: root.suggest.asking ? root.suggest.said : "", playing: root.player.playing, id: root.player.id, at: root.player.at })
        onLoaded: k => {
            if (!k || !k.here) { done(); return }
            root.kept = k
            if (root.store.ready) root.putBack()
        }
    }
    Connections {
        target: root.store
        enabled: root.kept !== null && !place.live
        function onReadyChanged() { root.putBack() }
    }
    property var rowsAt: null               // the scroll, until the page's rows have come
    function putBack() {
        const k = kept, s = store
        if (!k || place.live) return
        if (k.words) {
            search.field.text = k.words
            // What it found, not asked of the directory again
            if (k.found && k.found.words === k.words.trim()) { s.wanted = s.foundFor = k.found.words; s.found = k.found.rows }
            else if (!search.address) search.look()
        }
        suggest.put(k.suggested || (k.asking ? { said: k.asking, asked: false } : null))
        forYou.field.text = suggest.said
        // The sidebar's podcast gone from it, here or on another device: New episodes
        const gone = !k.trail && k.here.podcast && !s.podcasts.some(p => p.id === k.here.podcast.id)
        places.trail = k.trail || []
        places.put(gone ? { view: "new" } : k.here)
        rowsAt = k.scroll || null
        scroll.resume(rowsAt)
        if (win.rows.length) rowsAt = null
        if (k.now && s.now) win.nowOpen = true
        // The sound went with the old window: on from where it was
        if (k.playing) s.refresh(() => { if (s.now && s.now.id === k.id) { player.seek(k.at); player.play() } })
        place.done()
    }
    // The picked row is shown as they come, which would let the scroll go
    Connections {
        target: root.win
        enabled: root.rowsAt !== null
        function onRowsChanged() {
            if (!root.win.rows.length) return
            const at = root.rowsAt
            root.rowsAt = null
            Qt.callLater(() => { if (scroll.held) scroll.resume(at) })
        }
    }
    // Something else asked for before it was back (`podcasts` over IPC): that is where the user is
    function drop() { if (kept && !place.live) place.done() }
}
