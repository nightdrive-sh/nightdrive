import QtQuick
import Quickshell
import Quickshell.Io
import "Fmt.js" as Fmt

// The window's side of lib/scan.py: the places for the sidebar, a place's last scan from the cache, and a scan with its
// progress. One scan at a time: a new one stops the one running. A closer look (graft) scans a folder of the tree on
// its own, for the detail the whole place's scan folded away (walk.py).
Item {
    id: root
    readonly property string helper: Quickshell.shellDir + "/../lib/scan.py"
    readonly property string unwire: Quickshell.shellDir + "/../lib/unwire.py"
    // A command with a path in it: Qt drops a byte of a name that isn't UTF-8 from argv, so each argument goes through
    // unwire.py, which gives the command the bytes (#4821). For the window's gio, xdg-open and wl-copy too.
    function argv(args) { return ["python3", "-I", unwire].concat(args.map(Fmt.wire)) }

    property var places: []                 // [{ name, path, glyph, disk: { size, free, used }, total?, scanned?, chosen? }]
    // Each scan and each read of the cache is a process of its own that knows its path, and only the latest one's answer
    // counts: a late one never passes for the place or folder asked for after it
    property var job: null                  // the scan that runs
    property var reading: null              // the read of the cache that load() waits for
    readonly property bool busy: job !== null
    readonly property string path: job ? job.path : ""          // what is being scanned
    readonly property bool graft: job !== null && job.graft     // a closer look, not the place's own scan
    property real expect: 0                 // the bytes it may come to (the last scan's), 0 if unknown
    property real files: 0
    property real bytes: 0
    property string folder: ""
    property string error: ""
    // The scans come as JSON text, for the window to parse: a JS object passed through a signal's var turns into a
    // map that is copied on every read, so the tree's folders would lose who they are (and the window's changes)
    signal loaded(string path, string json) // load()'s answer: the cached scan, or ""
    signal finished(string path, string json, bool graft)

    function refreshPlaces() { placesProc.running = true }
    function remember(path) { Quickshell.execDetached(argv(["python3", helper, "remember", path])); placesTimer.restart() }
    Timer { id: placesTimer; interval: 300; onTriggered: root.refreshPlaces() }

    function load(path) {
        reading = readJob.createObject(root, { path: path, command: argv(["python3", helper, "cached", path]) })
        reading.running = true
    }

    function scan(path, graft, expect) {
        cancel()
        reading = null                      // an older scan of it, if it still comes, isn't shown over the new one
        root.expect = expect || 0
        files = 0; bytes = 0; folder = path; error = ""
        job = scanJob.createObject(root, { path: path, graft: !!graft,
            command: argv(["python3", helper, "scan", path].concat(expect > 0 ? [String(Math.round(expect))] : [])) })
        job.running = true
    }
    function cancel() {
        const j = job
        job = null
        if (j) j.running = false
    }

    Component.onCompleted: refreshPlaces()

    Process {
        id: placesProc
        command: ["python3", root.helper, "places"]
        stdout: StdioCollector {
            onStreamFinished: { try { root.places = JSON.parse(text) } catch (e) { console.warn("scan.py places: " + e) } }
        }
    }

    Component {
        id: readJob
        Process {
            id: read
            property string path: ""
            stdout: StdioCollector { id: cached }
            onExited: {
                if (root.reading === read) { root.reading = null; root.loaded(path, cached.text.trim()) }
                destroy()
            }
        }
    }

    Component {
        id: scanJob
        Process {
            id: proc
            property string path: ""        // as asked; the result's own is the real path
            property bool graft: false
            property bool done: false       // the next line is the result
            stdout: SplitParser {
                onRead: line => {
                    if (root.job !== proc) return
                    if (proc.done) {
                        root.job = null
                        root.finished(proc.path, line, proc.graft)
                        if (!proc.graft) root.refreshPlaces()       // the place's size in the sidebar
                        return
                    }
                    let m
                    try { m = JSON.parse(line) } catch (e) { return }
                    if (m.p) { root.files = m.p[0]; root.bytes = m.p[1]; root.folder = m.p[2] }
                    else if (m.done) proc.done = true
                }
            }
            stderr: StdioCollector { id: err }
            onExited: code => {
                if (root.job === proc) {
                    root.job = null
                    root.error = err.text.trim().split("\n").pop() || "The scan stopped (" + code + ")"
                }
                destroy()
            }
        }
    }
}
