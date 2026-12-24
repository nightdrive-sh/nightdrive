import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// The settings on every computer, `nightdrive sync` over the Hub (#3359, docs/sync.md). Joining, a conflict's choice and
// installing the other computers' programs ask, so they are commands for a terminal; a sync without a question runs here.
Scope {
    id: p
    property bool active: false             // it shows: read again and again
    // nightdrive sync status --json: { joined, machine, state: ok|conflict|error, last_ok, error, conflicts: [{name}],
    // here: [lines changed here since], warnings, programs: { missing, removed_here } }
    property var st: ({})
    property bool syncing: false
    property string message: ""             // what a sync said when it didn't go through (a lock, a git error)
    signal changing()                       // something that shows is about to change
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property Times times: Times {}

    readonly property bool seen: st.joined !== undefined
    readonly property bool joined: st.joined === true
    readonly property bool conflict: st.state === "conflict"
    readonly property bool failed: st.state === "error" || message !== ""
    readonly property string lastSync: st.last_ok ? times.ago(st.last_ok) : "never"
    readonly property string conflictSaid: "Changed here and on another computer: " + (st.conflicts || []).map(c => c.name).join(", ")
    readonly property string said: message !== "" ? message
        : st.state === "error" ? "The last sync failed: " + (st.error || "unknown")
        : (st.warnings || []).length ? st.warnings.join(". ")
        : (st.here || []).length ? (st.here.length === 1 ? "1 change" : st.here.length + " changes") + " here to send" : ""
    // What the other computers have installed and this one hasn't (#3361): installed in a terminal, which asks first (sudo,
    // a plugin's installer). Those removed there are never removed here by a sync: said until it is removed here too, or
    // back on the list
    readonly property var missing: ((st.programs || {}).missing || []).map(m => m.name)
    readonly property var gone: ((st.programs || {}).removed_here || []).map(m => m.name)
    readonly property string joinSaid: "Your settings, and the programs you install, on every computer that joins"

    function read() { times.now = new Date(); statusProc.running = true }
    function sync() {
        if (syncing) return
        message = ""
        syncing = true
        syncProc.running = true
    }

    Timer { interval: 5000; repeat: true; running: p.active; onTriggered: p.read() }
    Sh {
        id: statusProc
        command: [p.bin, "sync", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { j = {} }
            // A status that failed (state error with no time) keeps the joined rows: only "joined" false offers join
            if (j.joined === undefined) {
                if (!p.seen) return
                j = Object.assign({}, p.st, { state: "error", error: "sync status didn't answer" })
            }
            // A sync since (a terminal's): what this one said before is old
            const later = j.last_try && p.st.last_try && j.last_try !== p.st.last_try
            if (!later && JSON.stringify(j) === JSON.stringify(p.st)) return
            p.changing()
            if (later) p.message = ""
            p.st = j
        }
    }
    Sh {
        id: syncProc
        // the JSON alone: a stray stderr line would break it
        script: "set -- bash -c '\"$HOME/.local/bin/nightdrive\" sync --json 2>/dev/null'\n" + Lasting.RUN
        // Its status file has the outcome (a conflict too, then Choose… opens a terminal); what stopped it before that
        // (another sync, the Hub left) only its own answer
        onResult: text => {
            p.changing()
            p.syncing = false
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            p.message = !j ? (text.trim().split("\n").pop() || "The sync didn't run")
                      : j.state === "error" ? (j.error || "The sync failed") : ""
            p.times.now = new Date()
            statusProc.reread()
        }
    }
}
