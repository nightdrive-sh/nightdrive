import QtQuick
import Quickshell.Io

// The episodes on their way to this computer, one at a time (`podcasts download`): those asked for by hand, then, when
// the settings say so, what is in Up Next. What is here already, and what goes once heard, is lib/media.py's.
Item {
    id: root
    required property var store
    property bool follows: false            // Up Next's come by themselves
    property var asked: []                  // by hand: [{ id, feed }]
    property var failed: ({})               // episode → when: not tried again at once
    property string coming: ""              // the one on its way
    property real part: 0                   // 0–1, below 0 when its size isn't known
    signal trouble(string why)

    readonly property var wanted: asked.concat(follows ? store.queue.map(e => ({ id: e.id, queued: true })) : [])
        .filter(e => store.downloads[e.id] === undefined)
    onWantedChanged: Qt.callLater(next)
    // "here", "coming", "waiting" or "" for an episode
    function state(id) {
        return store.downloads[id] !== undefined ? "here" : id === coming ? "coming" : wanted.some(e => e.id === id && !failed[id]) ? "waiting" : ""
    }
    function add(e) {
        delete failed[e.id]
        if (!asked.some(a => a.id === e.id)) asked = asked.concat([{ id: e.id, feed: e.feed || "" }])
    }
    // Stops one on its way or waiting, removes one that is here
    function drop(id) {
        const here = store.downloads[id] !== undefined
        failed[id] = Date.now()             // Up Next's: not begun again by itself
        asked = asked.filter(a => a.id !== id)
        if (id === coming) get.signal(2)    // ^C: it clears its half file away
        if (here) store.run([["download", id, "--remove"]])
    }
    function next() {
        if (get.running) return
        const e = wanted.find(w => !failed[w.id])
        if (!e) return
        coming = e.id
        part = 0
        get.said = ""
        get.command = store.command.concat(["download", e.id, "--lines"], e.feed ? ["--feed", e.feed] : [], e.queued ? ["--queued"] : [])
        get.running = true
    }
    // Up Next's that failed, a while later: the network may be back
    Timer { interval: 600000; repeat: true; running: root.follows; onTriggered: { root.failed = ({}); root.next() } }
    Process {
        id: get
        property string said: ""
        stdout: SplitParser { onRead: line => { try { const d = JSON.parse(line); root.part = d.size ? d.got / d.size : -1 } catch (e) {} } }
        stderr: SplitParser { onRead: line => get.said = line.replace(/^podcasts: /, "") }
        onExited: code => {
            const id = root.coming, byHand = root.asked.some(a => a.id === id)
            root.coming = ""
            if (code !== 0) {
                if (byHand) root.trouble(said)      // dropped by hand it isn't there any more
                root.failed[id] = Date.now()
            }
            root.asked = root.asked.filter(a => a.id !== id)
            root.store.refresh(() => root.next())
        }
    }
}
