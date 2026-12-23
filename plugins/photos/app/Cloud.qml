import QtQuick
import Quickshell
import Quickshell.Io
import "CloudWords.js" as CloudWords
import "Words.js" as Words
import "kit/FilePath.js" as FilePath

// Photos Cloud as the window has it: how it stands (`photos cloud status`), how far a run is, whichever program began it
// (progress.py's file), and the commands that change it, one after another. What takes long runs apart from the window
// (`photos cloud start`), so closing it stops nothing.
Item {
    id: root
    required property var store
    required property var toast
    property var status: null               // `photos cloud status --json`; null until it is known
    property var now: null                  // what is under way
    readonly property bool on: !!status && !!status.remote
    readonly property var state: CloudWords.state(status, now)

    // How it stands ------------------------------------------------------------------------------------------------------
    // It goes through the library's files, so not at each change of a library being copied in
    function refresh() { if (asker.running) asker.again = true; else asker.running = true }
    Component.onCompleted: refresh()
    Connections { target: root.store; function onStampChanged() { if (root.on) soon.restart() } }
    Timer { id: soon; interval: 3000; onTriggered: root.refresh() }
    // The network and the timer's runs say nothing here when they change
    Timer { interval: 300000; repeat: true; running: root.on; onTriggered: root.refresh() }
    Process {
        id: asker
        property bool again: false
        command: [root.store.command, "cloud", "status", "--json"]
        stdout: StdioCollector { id: said }
        stderr: StdioCollector { id: complaint }
        onExited: () => {
            let got = null
            try { got = JSON.parse(said.text) } catch (e) { console.warn(complaint.text.trim()) }
            if (got) {
                // The settings can't be read: it was set up, and it isn't well
                if (got.error && !got.remote) got.remote = "?"
                root.status = got
                root.now = got.running ? got.now : null
            }
            if (again) { again = false; running = true }
        }
    }
    FileView {
        id: progress
        path: root.on && root.status.now_file || ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.now = JSON.parse(text()) } catch (e) { return } still.restart() }
        onLoadFailed: if (root.now) { root.now = null; root.refresh() }
    }
    // A run that was killed leaves its file: one that has said nothing for a while is asked about
    Timer { id: still; interval: 15000; repeat: true; running: root.now !== null; onTriggered: root.refresh() }

    // What changes it ------------------------------------------------------------------------------------------------------
    // then(got): the command's answer, with error { kind, text } when it couldn't be done. input: for its stdin
    property var queue: []
    readonly property bool busy: queue.length > 0
    function run(args, then, input) {
        queue = queue.concat([{ args: args, then: then || (() => {}), input: input || "" }])
        if (queue.length === 1) next()
    }
    function next() { if (queue.length) one.createObject(root, { job: queue[0] }) }
    Component {
        id: one
        Process {
            id: process
            property var job
            property bool began: false
            property var got: null
            running: true
            command: [root.store.command, "cloud", job.args[0], "--json"].concat(job.args.slice(1))
            stdinEnabled: true
            // A line for each second of a fetch, and the answer last
            stdout: SplitParser {
                onRead: line => {
                    let d
                    try { d = JSON.parse(line) } catch (e) { return }
                    if (d.got !== undefined && process.job.told) process.job.told(d); else process.got = d
                }
            }
            stderr: StdioCollector { id: why }
            onStarted: { began = true; if (job.input) write(job.input); stdinEnabled = false }
            onExited: finish(got || { error: { kind: "failed", text: why.text.trim().split("\n").pop().replace(/^photos: /, "") || "Photos’ command failed." } })
            onRunningChanged: if (!running && !began) finish({ error: { kind: "failed", text: "Photos’ command couldn’t start." } })
            function finish(got) {
                root.queue = root.queue.slice(1)
                process.job.then(got)
                root.next()
                root.refresh()
                destroy()
            }
        }
    }
    function said_(got) { if (got.error) toast.show(got.error.text, { danger: true }); return !got.error }
    // upload, verify or rebuild, apart from the window
    function start(what, more) { run(["start", what].concat(more || []), got => { if (said_(got)) begun.restart() }) }
    // Its file comes a moment after it: one that ended before that is seen here
    Timer { id: begun; interval: 1500; onTriggered: root.refresh() }
    function set(args) { run(args, said_) }

    // Keep on this computer; those that are only in the cloud come at once
    property var getting: null              // { file, got, of, at, count }: the fetch under way
    function keep(photos, on) {
        const away = on ? photos.filter(p => !p.here).length : 0, seen = new Set()
        if (away) toast.show("Getting " + Words.photos(away) + " from the cloud…", { busy: true })
        queue = queue.concat([{
            args: [on ? "keep" : "unkeep", "--stdin", "--told"], input: photos.map(p => FilePath.wire(p.file)).join("\0"),
            told: d => {
                seen.add(d.file)
                toast.show("Getting " + (away > 1 ? seen.size + " of " + Words.photos(away) : "it") + " from the cloud… " + CloudWords.size(d.got) + " of " + CloudWords.size(d.of), { busy: true })
            },
            then: got => {
                store.again()
                if (!said_(got)) return
                const bad = got.failed || [], n = photos.length - bad.length
                if (bad.length) toast.show((bad.length > 1 ? Words.photos(bad.length) + " couldn’t come: " : "") + bad[0].why, { danger: true })
                else toast.show(on ? Words.photos(n) + (n === 1 ? " stays" : " stay") + " on this computer"
                                   : Words.photos(n) + " may be only in the cloud, when room is needed")
            }
        }])
        if (queue.length === 1) next()
    }

    // A place for the library: then(error text), "" when it is set up and its first upload has begun
    function setUp(remote, then) {
        run(["setup", remote], got => {
            if (got.error) { then(got.error.text); return }
            then("")
            // It has this library from before, and the record of that is lost here
            start(got.record ? "upload" : "rebuild")
            toast.show(got.record ? "Your photos are on their way to " + got.remote : "The cloud has this library from before: reading what is there")
        })
    }
}
