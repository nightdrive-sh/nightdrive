import QtQuick

// Where the window is: a page of the sidebar, or a podcast's or an episode's opened from it, with the way back, and
// which row is picked on each. A row stays the picked one by its id, however the list changes around it.
QtObject {
    id: root
    required property var store
    property string view: "new"             // new, queue, search, foryou, podcast or episode
    property var podcast: null              // the one whose page shows, as it was opened; the store has more of it
    property var episode: null
    property bool failed: false             // its page didn't come
    property var trail: []                  // the pages under this one
    property string pick: ""                // the picked row's id
    signal moved()

    function here() { return { view: view, podcast: podcast, episode: episode, pick: pick } }
    function put(p) {
        view = p.view
        podcast = p.podcast || null
        episode = p.episode || null
        pick = p.pick || ""
        failed = false
        const of = episode || podcast
        if (!of) store.close()
        else {
            const id = episode ? store.podcastOf(episode.id) : podcast.id || ""
            // One subscribed to is in the files; another's page comes from its feed
            const feed = store.podcasts.some(s => s.id === id) ? "" : of.feed || ""
            if (id === "" || id !== store.shown || !store.page) store.open(id, feed, got => { if (!got && root.view === p.view) root.failed = true })
        }
        moved()
    }
    // From the sidebar: a new start. Else on top of this one
    function to(p, fresh) {
        const same = p.view === view && (p.episode ? episode && p.episode.id === episode.id : p.podcast ? podcast && p.podcast.id && p.podcast.id === podcast.id : true)
        if (fresh) trail = []
        if (same) return
        if (!fresh) trail = trail.concat([here()])
        put(p)
    }
    function back() {
        if (!trail.length) return false
        const p = trail[trail.length - 1]
        trail = trail.slice(0, -1)
        put(p)
        return true
    }
    // What the way back is called
    readonly property string under: {
        const p = trail[trail.length - 1]
        return !p ? "" : p.view === "new" ? "New episodes" : p.view === "queue" ? "Up Next" : p.view === "search" ? "Search" : p.view === "foryou" ? "For you"
             : p.podcast ? p.podcast.title : p.episode ? p.episode.title : ""
    }
}
