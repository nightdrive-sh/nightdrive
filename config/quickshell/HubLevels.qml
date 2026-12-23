import QtQuick
import Quickshell
import qs.kit

// The launcher's Settings › Hub: Nightdrive Hub, which carries Tasks between the person's computers (#3391, #3397;
// docs/hub.md, config/hub). What a person wants to know here: which Hub, whether the sync works (when it last went
// through, what the last try met), what each app's last sync did, and a way to sync now. While not joined, Set up and
// Join open `nightdrive hub setup` / `join` in a terminal (#4333): both ask questions and may need sudo, which a
// launcher row can't, so the terminal is the UI. Leaving stays on the command line.
// Its Settings section is `nightdrive sync` (#3359, docs/sync.md): join and a conflict's choice open in a terminal,
// which asks; a sync without one runs here, its state read from `nightdrive sync status --json`.
// Launcher.qml asks it like its other Levels files; its state (`nightdrive hub status --json`) is read when the
// launcher opens (the Settings row's summary) and every few seconds while the page is open. Modelled on CompanionLevels.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["hub"]
    readonly property var titles: ({ hub: "Settings › Hub" })
    readonly property var parents: ({ hub: "settings" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string copied: launcher ? launcher.rowCopy.copied : ""
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"

    // nightdrive hub status --json: { joined, url, state: ok|offline|error|hub_changed, error, last_ok, last_try,
    // lines: {app: text}, reminders: {on, where} }. hub_changed: another Hub answers at the address, and nothing syncs until it is joined again
    // (#4348)
    property var st: ({})
    property bool syncing: false
    property string message: ""     // what Sync now said when it didn't go through
    property date now: new Date()   // for "3 min ago", moved on by the timer
    // nightdrive sync status --json: { joined, machine, state: ok|conflict|error, last_ok, error, conflicts: [{name}],
    // here: [lines changed here since], warnings }
    property var sst: ({})
    property bool setSyncing: false
    property string setMessage: ""  // what Sync settings said when it didn't go through (a lock, a git error)

    readonly property bool joined: st.joined === true
    // The Settings row's summary: the state at a glance, nothing while not joined
    readonly property bool changed: st.state === "hub_changed"
    readonly property string summary: !joined ? "" : syncing ? "syncing…" : changed ? "stopped" : st.state === "error" ? "failed"
                                      : st.state === "offline" ? "out of reach" : st.last_ok ? ago(st.last_ok) : ""

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }
    // A word for the terminal's bash -c script, single-quoted: the URL comes from the config file, not from code
    function quote(w) { return "'" + String(w).replace(/'/g, "'\\''") + "'" }

    // "2026-11-23T18:38:06+0200" (cli.now) as a Date: JavaScript wants the offset's colon
    function parse(t) { return new Date(String(t).replace(/([+-]\d\d)(\d\d)$/, "$1:$2")) }
    function ago(t) {
        const d = parse(t)
        if (isNaN(d)) return ""
        const min = Math.floor((now - d) / 60000)
        if (min < 1) return "just now"
        if (min < 60) return min + " min ago"
        const sameDay = d.toDateString() === now.toDateString()
        return (sameDay ? "today" : Regional.format(d, "day")) + " " + Regional.format(d, "time")
    }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "hubsync") return syncing ? "" : "Enter: sync now"
        if (cur.kind === "stat" && cur.copy !== undefined) return "Enter: copy"
        if (cur.kind === "hubterm" || cur.kind === "syncterm") return "Enter: open in a terminal"
        if (cur.kind === "setsync") return setSyncing ? "" : "Enter: sync the settings now"
        return ""
    }
    function opened() { statusProc.running = true }
    function entered(level) { if (level === "hub") { message = ""; now = new Date(); statusProc.running = true; setMessage = ""; syncStatusProc.running = true } }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "hub") return { all: rows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "hubterm") {
            launcher.open = false
            Quickshell.execDetached(launcher.term('"$1" hub ' + it.sub_cmd, s.bin))
            return true
        }
        if (it.kind === "syncterm") {
            launcher.open = false
            Quickshell.execDetached(launcher.term('"$1" sync ' + it.sub_cmd, s.bin))
            return true
        }
        if (it.kind === "setsync") {
            if (!setSyncing) { sel(); setMessage = ""; setSyncing = true; setSyncProc.running = true }
            return true
        }
        if (it.kind !== "hubsync") return false
        if (!syncing) {
            sel()
            message = ""
            syncing = true
            syncProc.running = true
        }
        return true
    }

    function rows() {
        if (!joined) return [
            { kind: "note", name: "Not joined to a Hub. Tasks stays on this computer only." },
            // setup asks where the Hub goes (here, another machine over ssh, one running already); join finds it in
            // the tailnet. Each ends joined, and the page's status timer then shows the joined rows.
            { kind: "hubterm", name: "Set up a Hub…", glyph: "server-cog", sub_cmd: "setup", summary: "nightdrive hub setup" },
            { kind: "hubterm", name: "Join a Hub…", glyph: "log-in", sub_cmd: "join", summary: "nightdrive hub join" },
            { kind: "note", name: "Set it up once, then join from your other computers (docs: Hub)" }
        ]
        // What the last try met, and what each app's sync did, go in a row's second line (`sub`), which wraps on a
        // narrow card where a name or a hint would be cut
        const trouble = st.state === "offline" ? "Out of reach: the changes wait here and go with the next sync"
                      : changed ? "Another Hub answers at this address: the Hub set up again, or someone else's machine "
                                  + "under its name. Nothing syncs until you join it again."
                      : st.state === "error" ? "The last try failed: " + (st.error || "unknown") : ""
        const r = [
            // The address on its own line, which wraps: a tailnet name with its port is cut beside the name on a
            // small screen. Enter copies it.
            { kind: "stat", name: "Hub", glyph: "server", copy: st.url, sub: st.url, summary: copied === st.url ? "copied" : "" },
            Object.assign({ kind: "stat", name: "Last sync", summary: st.last_ok ? ago(st.last_ok) : "never",
                            glyph: changed ? "shield-alert" : st.state === "error" ? "circle-alert" : st.state === "offline" ? "cloud-off" : "circle-check" },
                          trouble !== "" ? { sub: trouble } : {}),
            Object.assign({ kind: "hubsync", name: "Sync now", glyph: "refresh-cw", summary: syncing ? "syncing…" : "" },
                          message !== "" ? { sub: message } : {})
        ]
        // The Hub's nightly copy off its machine (install-server.sh --offsite), where it has one: a machine nobody looks at
        const off = st.offsite
        if (off)
            r.splice(2, 0, Object.assign({ kind: "stat", name: "The Hub's backup", summary: off.last_ok ? ago(off.last_ok) : "none yet",
                                           glyph: off.failed || off.late ? "circle-alert" : "archive" },
                                         off.failed ? { sub: "The last try failed. On the Hub's machine: systemctl --user status nightdrive-hub-offsite" }
                                         : off.late ? { sub: "None in 3 days: is the Hub's nightly run on? On its machine: systemctl --user list-timers" } : {}))
        // join asks in a terminal, after saying whose machine it is: the person decides there, not by one Enter here
        if (changed)
            r.splice(2, 0, { kind: "hubterm", name: "Use the new Hub…", glyph: "log-in", sub_cmd: "join " + quote(st.url || ""),
                             summary: "nightdrive hub join" })
        const lines = st.lines || {}
        const apps = Object.keys(lines)
        if (apps.length) {
            r.push({ kind: "header", name: "Apps" })
            apps.forEach(a => r.push({ kind: "stat", name: a === "settings" ? "Settings sync" : a === "mail-notes" ? "Mail's notes" : a === "remind" ? "Reminders" : a.charAt(0).toUpperCase() + a.slice(1), glyph: ({ tasks: "list-checks", notes: "notebook-pen", inbox: "inbox", recorder: "mic", deck: "disc-3", snippets: "text-cursor-input", "mail-notes": "sticky-note", settings: "sliders-horizontal", remind: "alarm-clock", podcasts: "podcast" })[a] || "folder-sync",
                                       sub: a === "remind" ? reminders() : lines[a] }))
        }
        r.push.apply(r, settingsRows())
        // live: nightdrive-hub-live.service, which syncs within seconds of a change here or on the Hub (#4069)
        r.push({ kind: "note", name: (st.live === false ? "Syncs every few minutes (on every change: nightdrive hub timer on)"
                                                         : "Syncs on every change, here or on the Hub") + ". Leave: nightdrive hub leave" })
        return r
    }

    // Whether the Hub's machine tells the phone a reminder while this computer is off (#5733): an app line of its own
    // only says that a sync went, and nothing goes until the service is set up
    function reminders() {
        return (st.reminders || {}).on === true
             ? "On your phone while this computer is off · " + (st.lines || {}).remind
             : "On this computer only. On your phone while it is off: nightdrive hub setup USER@HOST rules on (docs: Hub)"
    }

    // Settings: the theme and the top bar through `nightdrive sync` (#3359)
    function settingsRows() {
        const r = [{ kind: "header", name: "Settings" }]
        if (sst.joined !== true) return r.concat([
            { kind: "syncterm", name: "Sync settings…", glyph: "folder-sync", sub_cmd: "join", summary: "nightdrive sync join" },
            { kind: "note", name: "Your settings, and the programs you install, on every computer that joins (docs: Settings on several machines)" }
        ])
        if (sst.state === "conflict")
            return r.concat([{ kind: "syncterm", name: "Choose between two values…", glyph: "git-merge", sub_cmd: "",
                               summary: "nightdrive sync",
                               sub: "Changed here and on another computer: " + (sst.conflicts || []).map(c => c.name).join(", ") }])
        const sub = setMessage !== "" ? setMessage
                  : sst.state === "error" ? "The last sync failed: " + (sst.error || "unknown")
                  : (sst.warnings || []).length ? sst.warnings.join(". ")
                  : (sst.here || []).length ? (sst.here.length === 1 ? "1 change" : sst.here.length + " changes") + " here to send" : ""
        r.push(Object.assign({ kind: "setsync", name: "Sync settings", glyph: "refresh-cw",
                               summary: setSyncing ? "syncing…" : sst.last_ok ? ago(sst.last_ok) : "never" },
                             sub !== "" ? { sub: sub } : {}))
        // What the other computers have installed and this one hasn't (#3361): installed in a terminal, which asks
        // first (sudo, a plugin's installer)
        const missing = (sst.programs || {}).missing || []
        if (missing.length)
            r.push({ kind: "syncterm", name: "Install programs from your other computers…", glyph: "package-plus",
                     sub_cmd: "programs install", summary: missing.length + "",
                     sub: missing.map(m => m.name).join(", ") })
        // Never removed here by a sync: said until it is removed here too, or back on the list
        const gone = (sst.programs || {}).removed_here || []
        if (gone.length)
            r.push({ kind: "note", name: "Removed on another computer, still here: " + gone.map(m => m.name).join(", ")
                                         + " (Launcher › System › Remove)" })
        return r
    }

    Timer { interval: 5000; repeat: true; running: s.shown; onTriggered: { s.now = new Date(); statusProc.running = true } }
    Sh {
        id: statusProc
        command: [s.bin, "hub", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { j = {} }
            if (JSON.stringify(j) === JSON.stringify(s.st)) return
            s.sel()
            s.st = j
        }
    }
    Sh {
        id: syncStatusProc
        command: [s.bin, "sync", "status", "--json"]
        onResult: text => {
            let j
            try { j = JSON.parse(text) } catch (e) { j = {} }
            // A status that failed (state error with no time) keeps the joined rows: only "joined" false offers join
            if (j.joined === undefined && s.sst.joined !== undefined) j = Object.assign({}, s.sst, { state: "error", error: "sync status didn't answer" })
            // A sync since (a terminal's): what Sync settings said before is old
            if (j.last_try && s.sst.last_try && j.last_try !== s.sst.last_try) s.setMessage = ""
            if (JSON.stringify(j) === JSON.stringify(s.sst)) return
            s.sel()
            s.sst = j
        }
    }
    Sh {
        id: setSyncProc
        script: "'" + s.bin + "' sync --json 2>/dev/null"     // the JSON alone: a stray stderr line would break it
        // Its status file has the outcome (a conflict too, then Choose… opens a terminal); what stopped it before
        // that (another sync, the Hub left) only its own answer
        onResult: text => {
            s.sel()
            s.setSyncing = false
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            s.setMessage = !j ? (text.trim().split("\n").pop() || "The sync didn't run")
                         : j.state === "error" ? (j.error || "The sync failed") : ""
            s.now = new Date()
            syncStatusProc.running = true
        }
    }
    Sh {
        id: syncProc
        script: "'" + s.bin + "' hub sync --json"
        onResult: text => {
            s.sel()
            s.syncing = false
            let j
            try { j = JSON.parse(text) } catch (e) { j = null }
            // Offline isn't a failure (the status says it); anything the command said on its own is
            if (!j) s.message = text.trim().split("\n").pop() || "The sync didn't run"
            s.now = new Date()
            statusProc.running = true
        }
    }
}
