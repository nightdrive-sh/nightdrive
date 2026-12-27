import QtQuick
import Quickshell
import Quickshell.Io

// Reader's side of lib/reader.py: the feeds and articles (view), fetching, adding, renaming and removing feeds, an article's text,
// and the marks (read, saved, read later), which go one at a time in the order they were made.
Item {
    id: s
    readonly property string helper: Quickshell.shellDir + "/../lib/reader.py"
    property var feeds: []          // [{ id, url, title, site, error, fetched, unread, count }]
    property var items: []          // newest first: [{ id, feed, title, link, author, published, summary, image, words, read, saved, score }]
    property bool loaded: false
    property bool fetching: false
    property bool keeping: false        // the new stories' texts and pictures being kept for reading offline
    property bool keepAgain: false      // a fetch ended meanwhile: its stories weren't in the run, which goes again
    property bool offline: false        // the last fetch reached no feed: the header says so, and it tries every minute
    property bool adding: false
    property double lastFetch: 0
    signal reloaded()
    signal added(var feed)
    signal addFailed(string message)
    signal articleLoaded(string id, var data)

    // A view reads the marks as it starts: one begun before a mark was written comes without it, and taken, it put a story
    // just read back in New and its count until the next fetch (#6167). It is left, and read again once the marks are written
    property bool marked: false         // since the view that runs began, or still to be written then
    function load() {
        if (viewProc.running) return
        marked = markProc.running || queue.length > 0
        viewProc.running = true
    }
    Process {
        id: viewProc
        command: ["python3", s.helper, "view"]
        stdout: StdioCollector {
            onStreamFinished: {
                if (s.marked) { reloadTimer.restart(); return }
                let d
                try { d = JSON.parse(text) } catch (e) { console.warn("reader.py view: " + e); return }
                s.feeds = d.feeds
                s.items = d.items
                s.offline = !!d.offline
                s.loaded = true
                s.reloaded()
            }
        }
    }

    function fetch() {
        if (fetching) return
        fetching = true
        fetchProc.running = true
    }
    // The feeds first, and the list shows their new stories; then their texts and pictures for reading offline, in a
    // process of their own (lib/offline.py), and the view again for what they brought
    Process {
        id: fetchProc
        command: ["python3", s.helper, "fetch", "--feeds"]
        onExited: {
            s.fetching = false; s.lastFetch = Date.now(); s.load()
            if (s.keeping) s.keepAgain = true
            else { s.keeping = true; keepProc.running = true }
        }
    }
    Process {
        id: keepProc
        command: ["python3", s.helper, "offline"]
        onExited: {
            s.load()
            if (s.keepAgain) { s.keepAgain = false; Qt.callLater(() => { keepProc.running = true }) }
            else s.keeping = false
        }
    }
    // Offline, a fetch every minute finds the network once it is back (one with none fails at once), with no error
    Timer { interval: 60000; repeat: true; running: s.offline; onTriggered: s.fetch() }

    // url: what was pasted, a feed's or a site's address
    function add(url) {
        if (adding || !url.trim()) return
        adding = true
        addProc.command = ["python3", s.helper, "add", url.trim()]
        addProc.running = true
    }
    Process {
        id: addProc
        stdout: StdioCollector {
            onStreamFinished: {
                s.adding = false
                let d = null
                try { d = JSON.parse(text) } catch (e) {}
                if (!d) s.addFailed("Couldn't add it")
                else if (d.error) s.addFailed(d.error)
                else { s.added(d); s.load() }
            }
        }
    }

    // An article's text: the last one asked for wins (paging quickly through articles doesn't queue their pages)
    property string wantArticle: ""
    function article(id) {
        wantArticle = id
        if (!articleProc.running) { articleProc.command = ["python3", s.helper, "article", id]; articleProc.running = true }
    }
    Process {
        id: articleProc
        stdout: StdioCollector {
            onStreamFinished: {
                const asked = articleProc.command[3]
                let d = null
                try { d = JSON.parse(text) } catch (e) {}
                if (asked === s.wantArticle) s.articleLoaded(asked, d || { blocks: [], error: "Couldn't read the article" })
                else Qt.callLater(s.article, s.wantArticle)     // later: the process may still count as running
            }
        }
    }

    // The marks: `reader.py seen ID`, `save ID`…, run one after another
    property var queue: []
    function run(args) {
        marked = true
        queue = queue.concat([args])
        if (!markProc.running) next()
    }
    function next() {
        if (!queue.length) return
        markProc.command = ["python3", s.helper].concat(queue[0])
        queue = queue.slice(1)
        markProc.running = true
    }
    Process { id: markProc; onExited: s.next() }

    function opened(id) { run(["opened", id]) }
    function setRead(id, on) { run([on ? "seen" : "unseen", id]) }
    function setSaved(id, on) { run([on ? "save" : "unsave", id]) }
    function setLater(id, on) { run([on ? "later" : "unlater", id]) }
    function readFeed(id) { run(["seen-feed", id]) }
    // Gone from the feeds at once (the Feeds page, the sidebar), as rename shows its name: the view read again comes
    // only once the queue has run, seconds for many, and meanwhile they could be opened or asked about again
    function remove(id) { run(["remove", id]); feeds = feeds.filter(f => f.id !== id); reloadTimer.restart() }
    // A feed's name ("" for its own, tidied by reader.py): shown at once, and the view read again for the name it got
    function rename(id, name) {
        run(["rename", id, name])
        if (name) feeds = feeds.map(f => f.id === id ? Object.assign({}, f, { title: name }) : f)
        reloadTimer.restart()
    }
    // The view after a removal or a rename, or a mark made during one, once the queue has run it
    Timer { id: reloadTimer; interval: 600; onTriggered: if (markProc.running) restart(); else s.load() }
}
