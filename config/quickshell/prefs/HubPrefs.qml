import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Nightdrive Hub, which carries Tasks and the rest between the person's computers (#3391, #3397; docs/hub.md, config/hub):
// which Hub, whether the sync works, what each app's last sync did, and a sync now. Setting one up and joining ask
// questions and may need sudo, so they are commands for a terminal (#4333). Leaving stays on the command line.
Scope {
    id: p
    property bool active: false             // it shows: read again and again
    // nightdrive hub status --json: { joined, url, state: ok|offline|error|hub_changed, error, last_ok, last_try, offsite,
    // live, lines: {app: text}, reminders: {on, where} }. hub_changed: another Hub answers at the address, and nothing
    // syncs until it is joined again (#4348)
    property var st: ({})
    property bool syncing: false
    property string message: ""             // what Sync now said when it didn't go through
    signal changing()                       // something that shows is about to change
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property Times times: Times {}

    readonly property bool seen: st.joined !== undefined
    readonly property bool joined: st.joined === true
    readonly property bool changed: st.state === "hub_changed"
    readonly property bool failed: changed || st.state === "error"
    // The state at a glance, nothing while not joined
    readonly property string summary: !joined ? "" : syncing ? "syncing…" : changed ? "stopped" : st.state === "error" ? "failed"
                                      : st.state === "offline" ? "out of reach" : st.last_ok ? times.ago(st.last_ok) : ""
    readonly property string lastSync: st.last_ok ? times.ago(st.last_ok) : "never"
    readonly property string glyph: changed ? "shield-alert" : failed ? "circle-alert" : st.state === "offline" ? "cloud-off" : "circle-check"
    readonly property string trouble: st.state === "offline" ? "Out of reach: the changes wait here and go with the next sync"
        : changed ? "Another Hub answers at this address: the Hub set up again, or someone else's machine "
                    + "under its name. Nothing syncs until you join it again."
        : st.state === "error" ? "The last try failed: " + (st.error || "unknown") : ""
    // The Hub's nightly copy off its machine (install-server.sh --offsite), where it has one: a machine nobody looks at
    readonly property var offsite: !st.offsite ? null : { text: st.offsite.last_ok ? times.ago(st.offsite.last_ok) : "none yet",
        wrong: !!(st.offsite.failed || st.offsite.late),
        said: st.offsite.failed ? "The last try failed. On the Hub's machine: systemctl --user status nightdrive-hub-offsite"
            : st.offsite.late ? "None in 3 days: is the Hub's nightly run on? On its machine: systemctl --user list-timers" : "" }
    // [{ id, name, glyph, said }]
    readonly property var apps: Object.keys(st.lines || {}).map(a => ({ id: a, name: names[a] || a.charAt(0).toUpperCase() + a.slice(1),
        glyph: glyphs[a] || "folder-sync", said: a === "remind" ? reminders : st.lines[a] }))
    readonly property var names: ({ settings: "Settings sync", "mail-notes": "Mail's notes", remind: "Reminders and rules" })
    readonly property var glyphs: ({ tasks: "list-checks", notes: "notebook-pen", inbox: "inbox", recorder: "audio-lines", deck: "disc-3", snippets: "text-cursor-input",
                                     "mail-notes": "sticky-note", settings: "sliders-horizontal", remind: "alarm-clock", podcasts: "podcast", maps: "map", reader: "bookmark" })
    // Whether the Hub's machine tells the phone a reminder and runs the rules marked for it while this computer is off
    // (#5733), and has Home Assistant for them (#5735): an app line of its own only says that a sync went, and nothing goes until the service is set up
    readonly property string reminders: (st.reminders || {}).on === true
        ? "On the Hub while this computer is off" + (st.reminders.home ? ", with Home Assistant" : "") + " · " + (st.lines || {}).remind
        : "On this computer only. On your phone while it is off: nightdrive hub setup USER@HOST rules on (docs: Hub)"
    // live: nightdrive-hub-live.service, which syncs within seconds of a change here or on the Hub (#4069)
    readonly property bool live: st.live !== false
    readonly property string onceSaid: "Set it up once, then join from your other computers"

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
        command: [p.bin, "hub", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { return }    // no answer: not the same as not joined
            if (JSON.stringify(j) === JSON.stringify(p.st)) return
            p.changing()
            // A sync since: what this one said before is old, and would hide what the new one met
            if (p.st.last_try && j.last_try !== p.st.last_try) p.message = ""
            p.st = j
        }
    }
    Sh {
        id: syncProc
        script: 'set -- "$HOME/.local/bin/nightdrive" hub sync --json\n' + Lasting.RUN
        onResult: text => {
            p.changing()
            p.syncing = false
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            // Offline isn't a failure (the status says it); anything the command said on its own is
            if (!j) p.message = text.trim().split("\n").pop() || "The sync didn't run"
            p.times.now = new Date()
            statusProc.reread()
        }
    }
}
