import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// What Podcasts shows, from the podcasts command (lib/window.py's view), read again whenever its files change: by this
// window, the command, the Hub's sync. Every change goes through run(), one after another, and answers with the view, so
// one asked for earlier never replaces a later one. What waits for the network (net) has a queue of its own, as a slow server must
// not hold up saving how far one is.
Item {
    id: s
    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/cli.py"]
    property string host: ""
    property var podcasts: []       // [{ id, title, author, about, image, feed, subscribed, episodes, latest, error }]
    property var fresh: []          // New episodes, the newest first: [{ id, podcast, title, about, url, secs, published, image, place, played, queued, by, at }]
    property var queue: []
    property var now: null          // what plays, or played last
    property var downloads: ({})    // episode → bytes, on this computer
    property var page: null         // the podcast's page that shows: { id, title …, items: [episodes] }
    property string shown: ""       // its id
    property var others: []         // ids of episodes shown from elsewhere (For you's): also has what was done to them
    property var also: ({})         // episode → { place, played, queued, at, by }
    onOthersChanged: if (ready && others.length) refresh()
    property bool ready: false
    property bool fetching: false
    property string text: ""
    signal failed(string why)
    signal viewed()

    function podcastOf(ep) { return ep ? ep.split("/")[0] : "" }
    // How many of its new episodes wait
    readonly property var counts: { const n = {}; for (const e of fresh) { const p = podcastOf(e.id); n[p] = (n[p] || 0) + 1 } return n }

    function take(d, text) {
        if (text === s.text) return
        s.text = text
        host = d.host
        podcasts = d.podcasts
        fresh = d.new
        queue = d.queue
        downloads = d.downloads
        also = d.also
        // A page asked for earlier isn't put over the one now open
        if (d.page && d.page.id === shown) page = d.page
        else if (page && page.id === shown && d.podcasts.some(p => p.id === shown) !== page.subscribed) {
            // Unsubscribed, here or on another device, and its feed gone with it: what shows stays, and can be had again
            const on = !page.subscribed, feed = page.feed
            page = Object.assign({}, page, { subscribed: on, items: page.items.map(e => Object.assign({}, e, { feed: on ? "" : feed })) })
        }
        now = d.now
        ready = true
        viewed()
    }
    function plain(why) { return why.replace(/^podcasts: /, "") }

    // steps: the command's arguments, one array for each change; the last answers with the view. then(whether all went well)
    function run(steps, then) {
        let bad = ""
        steps.forEach((args, i) => local.run(args.concat(i === steps.length - 1 ? ["--view", s.shown].concat(s.others.length ? ["--also", s.others.join(",")] : []) : []), (d, why, text) => {
            if (why && !bad) { bad = why; s.failed(s.plain(why)) }
            if (d && d.podcasts) s.take(d, text)
            if (i === steps.length - 1) {
                if (bad && !d) s.refresh()
                if (then) then(!bad)
            }
        }))
    }
    function refresh(then) { run([["view"]], then) }
    // A podcast's page: at once for one subscribed to; another's by its feed's address, from the network. then(its id, "" when it failed)
    property int opens: 0
    function open(id, feed, then) {
        const mine = ++opens
        shown = id
        if (page && page.id !== id) drop()
        if (!feed) {
            refresh(() => {
                const there = !!page && page.id === id
                if (!there && mine === s.opens) s.failed("This podcast’s address isn’t known here: Search finds it")
                if (then) then(there ? id : "")
            })
            return
        }
        net.run(["show", feed, "--json"], (d, why) => {
            if (!d) { if (mine === s.opens) s.failed(s.plain(why)); if (then) then(""); return }
            const feedOf = d.subscribed ? {} : { feed: d.feed }
            d.items = d.items.map(e => Object.assign({}, e, feedOf))
            if (mine === s.opens) { s.shown = d.id; s.page = d; s.text = "" }
            if (then) then(d.id)
        })
    }
    function close() { opens++; shown = ""; drop() }
    // The next view is then read even when it says the same as the last: its page is wanted anew
    function drop() { page = null; text = "" }
    function subscribe(feed, then) {
        net.run(["subscribe", feed, "--json"], (d, why) => {
            if (!d) s.failed(s.plain(why))
            s.refresh(() => { if (then) then(d) })
        })
    }
    function fetch() {
        if (fetching) return
        fetching = true
        net.run(["fetch", "--json"], (d, why) => {
            s.fetching = false
            const n = d ? Object.keys(d.errors).length : 0
            if (!d) s.failed(s.plain(why))
            else if (n) s.failed(n === 1 ? "A podcast’s feed can’t be read: its page tells why" : n + " podcasts’ feeds can’t be read: their pages tell why")
            s.refresh()
        })
    }

    AppCli { id: local; command: s.command }
    AppCli { id: net; command: s.command }

    Process {
        id: watch
        command: s.command.concat(["watch"])
        running: true
        stdout: SplitParser { onRead: again.restart() }
        onExited: revive.start()
    }
    Timer { id: again; interval: 60; onTriggered: s.refresh() }
    Timer { id: revive; interval: 5000; onTriggered: { watch.running = true; s.refresh() } }
    // Yesterday's Today, and what turned too old to be new
    Timer { interval: 600000; repeat: true; running: true; onTriggered: s.refresh() }

    // Search: the last words asked win -----------------------------------------------------------------------------------
    property var found: null            // null: nothing asked yet
    property string foundFor: ""
    property string wanted: ""
    property string trouble: ""
    readonly property bool searching: wanted !== foundFor
    function find(words) {
        wanted = words
        if (!words) { foundFor = ""; found = null; trouble = "" }
        else if (!finder.running) seek()
    }
    function seek() {
        finder.words = wanted
        finder.command = command.concat(["search", "--json", "--", wanted])
        finder.running = true
    }
    Process {
        id: finder
        property string words
        stdout: StdioCollector { id: out }
        onExited: {
            if (!s.wanted) return
            if (words !== s.wanted) { Qt.callLater(s.seek); return }
            let d = null
            try { d = JSON.parse(out.text) } catch (e) {}
            s.trouble = Array.isArray(d) ? "" : d && d.error ? d.error : "The search didn’t work."
            s.found = Array.isArray(d) ? d : []
            s.foundFor = words
        }
    }

    Component.onCompleted: refresh()
}
