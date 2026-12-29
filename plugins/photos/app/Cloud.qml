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
    readonly property bool reads: on && !!status.reads      // another computer writes it, and this one only looks
    readonly property string writer: reads ? CloudWords.writer(status) : ""
    readonly property var state: CloudWords.state(status, now)

    // How it stands ------------------------------------------------------------------------------------------------------
    // It goes through the library's files, so not at each change of a library being copied in
    signal asked()                          // it has been, whatever came of it
    function refresh() { if (asker.running) asker.again = true; else asker.running = true }
    Component.onCompleted: refresh()
    Connections {
        target: root.store
        function onStampChanged() { if (root.on) soon.restart() }
        // A change made here: one of photos that are only in the cloud changes no file, so the watch says nothing of it
        function onHeldChanged() { if (root.on && !root.store.held) soon.restart() }
        function onNotFetched() { root.refresh() }
    }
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
                const was = root.status
                root.status = got
                root.now = got.running ? got.now : null
                // Looked at since: what came from there is on no disk that the watch looks at
                if (got.reads && !got.running && !(was && was.reads && !was.running && was.read === got.read && was.pictures === got.pictures)) { store.asked = ({}); store.again() }
            }
            if (again) { again = false; running = true } else root.asked()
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
    readonly property bool busy: settings.jobs.length > 0
    CloudQueue { id: settings; command: root.store.command; onDid: root.refresh() }
    // Originals coming here may take hours, and a setting changed meanwhile (removal turned off) is to hold at once
    CloudQueue { id: originals; command: root.store.command; onDid: root.refresh() }
    function run(args, then, input) { settings.add({ args: args, then: then || (() => {}), input: input || "" }) }
    function said_(got) { if (got.error) toast.show(got.error.text, { danger: true }); return !got.error }
    // upload, verify, rebuild or refresh, apart from the window. then(got) says itself what is wrong, if anything
    function start(what, more, then) {
        run(["start", what].concat(more || []), got => { if (then) then(got); if (then ? !got.error : said_(got)) begun.restart() })
    }
    // Its file comes a moment after it: one that ended before that is seen here
    Timer { id: begun; interval: 1500; onTriggered: root.refresh() }
    function set(args) { run(args, said_) }

    // Files for another program, where this computer only looks at the cloud: then([path]) once the originals are in the cache
    function paths(photos, then) {
        toast.show("Downloading " + (photos.length === 1 ? "it" : Words.photos(photos.length)) + " from the cloud…", { busy: true })
        originals.add({ args: ["fetch", "--stdin"], input: photos.map(p => FilePath.wire(p.file)).join("\0"), then: got => {
            if (!said_(got)) return
            if (got.failed.length) { toast.show(got.failed[0].why, { danger: true }); return }
            then(photos.map(p => got.paths[p.file]))
        } })
    }

    // Keep on this computer; those that are only in the cloud come at once
    function keep(photos, on) {
        const away = on ? photos.filter(p => !p.here).length : 0, seen = new Set()
        if (away) toast.show("Downloading " + Words.photos(away) + " from the cloud…", { busy: true })
        originals.add({
            args: [on ? "keep" : "unkeep", "--stdin", "--told"], input: photos.map(p => FilePath.wire(p.file)).join("\0"),
            told: d => {
                seen.add(d.file)
                toast.show("Downloading " + (away > 1 ? seen.size + " of " + Words.photos(away) : "it") + " from the cloud… " + CloudWords.size(d.got) + " of " + CloudWords.size(d.of), { busy: true })
            },
            then: got => {
                store.again()
                if (!said_(got)) return
                const bad = got.failed || [], n = photos.length - bad.length
                if (bad.length) toast.show((bad.length > 1 ? Words.photos(bad.length) + " couldn’t be downloaded: " : "") + bad[0].why, { danger: true })
                else toast.show(on ? Words.photos(n) + (n === 1 ? " stays" : " stay") + " on this computer"
                                   : Words.photos(n) + " may be only in the cloud, when room is needed")
            }
        })
    }

    // A place for the library: then(error text), "" when it is set up and its first upload has begun
    function setUp(remote, then) {
        run(["setup", remote], got => {
            if (got.error) { then(got.error.text); return }
            then("")
            if (got.reads) {
                start("refresh")
                toast.show("Photos on " + got.writer + " writes this library: this computer only looks at it")
                return
            }
            // As the timer's: it waits for Wi-Fi, and is no second one beside that. When the cloud has this library from before, the
            // record of that is lost here
            start(got.record ? "upload" : "rebuild", got.record ? ["--auto"] : [])
            toast.show(got.record ? "Your photos go to " + got.remote + " from now on" : "The cloud has this library from before: reading what is there")
        })
    }
    // This computer writes it from now on, in the place of the one that did
    function takeOver() { run(["setup", status.remote, "--take-over"], got => { if (said_(got)) start("rebuild") }) }
    function leave() { run(["leave"], got => { if (said_(got)) { store.again(); toast.show("This computer doesn’t look at that library any more") } }) }
}
