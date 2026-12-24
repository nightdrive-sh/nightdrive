import QtQuick
import Quickshell.Io

// The covers' files, by their addresses: the podcasts command fetches and keeps them (lib/covers.py), as many at a time
// as are asked for while one batch is on its way.
Item {
    id: root
    required property var command
    property var files: ({})        // address → file, "" when it has none
    property int count: 0           // read by what shows one, so it looks again as more come
    property var waiting: ({})
    function file(url, seen) { return files[url] || "" }
    function want(url) {
        if (!url || files[url] !== undefined || waiting[url]) return
        waiting[url] = true
        soon.start()
    }
    property var late: ({})         // those of waiting that nothing answered for
    Timer { id: again; interval: 30000; onTriggered: { root.late = ({}); root.next() } }
    Timer { id: soon; interval: 20; onTriggered: root.next() }
    function next() {
        const urls = Object.keys(waiting).filter(u => files[u] === undefined && !late[u]).slice(0, 30)
        if (get.running || !urls.length) return
        get.asked = urls
        get.command = command.concat(["covers", "--"]).concat(urls)
        get.running = true
    }
    Process {
        id: get
        property var asked: []
        stdout: SplitParser {
            onRead: line => {
                try {
                    const d = JSON.parse(line)
                    if (d.path === null) return         // no network: later
                    root.files[d.url] = d.path
                    root.count++
                } catch (e) {}
            }
        }
        onExited: {
            // Unanswered, they go on waiting: the network may be back in a while
            for (const u of asked) if (root.files[u] !== undefined) delete root.waiting[u]; else root.late[u] = true
            if (Object.keys(root.late).length) again.start()
            root.next()
        }
    }
}
