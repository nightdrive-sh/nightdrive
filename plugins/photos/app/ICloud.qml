import QtQuick
import Quickshell.Io
import "ICloudWords.js" as ICloudWords

// Photos from iCloud as the window has it: how it stands (`photos icloud status`), how far a fetch is, whichever program began it
// (progress.py's file), and the commands that change it. A fetch runs apart from the window (`photos icloud start`), so closing it
// stops nothing; only the look before the first one is the window's own.
Item {
    id: root
    required property var store
    required property var toast
    property var status: null               // `photos icloud status --json`; null until it is known
    property var now: null                  // what is under way
    readonly property var state: ICloudWords.state(stands, now)
    readonly property var row: ICloudWords.row(stands, now)
    // The look's answer isn't on record, and it is to be said as any other
    readonly property var stands: again ? Object.assign({}, status, { signed: "expired" }) : status
    readonly property bool signedIn: !!status && status.signed !== "no"
    // Apple asks to sign in again: a fetch has seen it, or the look did
    readonly property bool again: !!status && (status.signed === "expired" || signedIn && looked !== null && !!looked.error && looked.error.kind === "signin")

    // How it stands ------------------------------------------------------------------------------------------------------
    function refresh() { if (asker.running) asker.again = true; else asker.running = true }
    // Not among what the start has to wait for: most have nothing here
    Timer { interval: 2000; running: root.status === null; onTriggered: if (!root.status) root.refresh() }
    // The timer's runs say nothing here when they begin
    Timer { interval: 300000; repeat: true; running: !!root.status && root.status.setUp; onTriggered: root.refresh() }
    Process {
        id: asker
        property bool again: false
        command: [root.store.command, "icloud", "status", "--json"]
        stdout: StdioCollector { id: said }
        stderr: StdioCollector { id: complaint }
        onExited: () => {
            let got = null
            try { got = JSON.parse(said.text) } catch (e) { console.warn(complaint.text.trim()) }
            if (got) { root.now = got.running; root.status = got }
            if (again) { again = false; running = true }
        }
    }
    FileView {
        id: progress
        path: root.status && root.status.now_file || ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: { try { root.now = JSON.parse(text()) } catch (e) { return } still.restart() }
        onLoadFailed: if (root.now) { root.now = null; root.refresh() }
    }
    // A run that was killed leaves its file: one that has said nothing for a while is asked about
    Timer { id: still; interval: 15000; repeat: true; running: root.now !== null; onTriggered: root.refresh() }

    // What changes it ------------------------------------------------------------------------------------------------------
    readonly property bool busy: jobs.jobs.length > 0
    CloudQueue { id: jobs; command: root.store.command; area: "icloud"; onDid: root.refresh() }
    function run(args, then) { jobs.add({ args: args, then: then || said_ }) }
    function said_(got) { if (got.error) toast.show(got.error.text, { danger: true }); return !got.error }
    // Its file comes a moment after it: one that ended before that is seen here
    Timer { id: begun; interval: 1500; onTriggered: root.refresh() }
    function start(byItself) { run(["start"].concat(byItself ? ["--auto"] : []), got => { if (said_(got)) begun.restart() }) }
    function stop() { run(["stop"]) }
    function auto(on) { run(["auto", on ? "on" : "off"], got => { if (said_(got) && on) start(true) }) }
    function signOut() { forget(); run(["signout"], got => { if (said_(got)) toast.show("Signed out of iCloud") }) }
    // Signed in: what was wrong before says nothing any more, and new photos needn't wait for the next hour
    function signed() { looked = null; refresh(); if (status && status.setUp && status.auto) start(true) }

    // What would come: { photos, bytes, known, free } or { error }, for the days asked (since: YYYY-MM-DD, "" for all)
    property var looked: null
    property string lookedSince: ""
    readonly property bool looking: looker.running
    function look(since) {
        looked = null
        lookedSince = since
        looker.command = [store.command, "icloud", "fetch", "--dry-run", "--json"].concat(since ? ["--since", since] : ["--all"])
        looker.stopped = false
        looker.running = true
    }
    function forget() { looker.stopped = true; looker.running = false; looked = null }
    Process {
        id: looker
        property bool stopped: false
        stdout: StdioCollector { id: found }
        stderr: StdioCollector { id: lost }
        onExited: () => {
            if (stopped) { root.refresh(); return }
            let got = null
            // Its files are for a terminal: of a whole library they are tens of thousands
            try { const all = JSON.parse(found.text); got = all.error ? { error: all.error } : { photos: all.photos, bytes: all.bytes, known: all.known, free: all.free } } catch (e) {}
            root.looked = got || { error: { kind: "failed", text: lost.text.trim().split("\n").pop().replace(/^photos: /, "") || "Photos’ command failed." } }
            root.refresh()
        }
    }
    // What is downloaded from now on: photos added since a day, or all with "". Automatically unless the user has turned that off;
    // then(error's text, "" when it is so)
    function choose(since, then) {
        const off = status.setUp && !status.auto
        run(["setup"].concat(since ? ["--since", since] : ["--all"]), got => {
            if (got.error) { then(got.error.text); return }
            looked = null
            then("")
            if (off) start(false); else auto(true)
        })
    }
}
